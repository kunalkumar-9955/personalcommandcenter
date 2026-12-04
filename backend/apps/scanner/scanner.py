"""
Local project scanner — Windows-first implementation.

Scans configured root directories to discover local projects.
Intelligently distinguishes real project directories from media/download folders.
Never reads source code, .env files, or sensitive file contents.

Default scan locations:
  - Windows Desktop (resolved dynamically from current user)
  - E:\
"""

import os
import re
import logging
from pathlib import Path
from typing import List, Optional, Set, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ── Project indicator files/dirs ─────────────────────────────────────────────
# A directory must contain at least one of these to be considered a project.
PROJECT_INDICATORS: Set[str] = {
    ".git",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "manage.py",
    "pom.xml",
    "build.gradle",
    "Cargo.toml",
    "composer.json",
    "vite.config.js",
    "vite.config.ts",
    "vite.config.mjs",
    "next.config.js",
    "next.config.ts",
    "next.config.mjs",
    "README.md",
    "Makefile",
    "setup.py",
    "go.mod",
    "Gemfile",
}

# Subdirectory names that, by themselves, boost project-confidence
# when present alongside indicator files.
PROJECT_STRUCTURE_DIRS: Set[str] = {"src", "app", "lib", "tests", "test"}

# ── Directories to skip during recursion ─────────────────────────────────────
DEFAULT_IGNORED_DIRS: Set[str] = {
    "node_modules",
    ".git",
    "venv",
    ".venv",
    "env",
    ".env",
    "__pycache__",
    "dist",
    "build",
    ".next",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    "target",
    ".idea",
    ".vscode",
    "vendor",
    "site-packages",
    ".tox",
    "eggs",
    ".eggs",
    "htmlcov",
    "buck-out",
    ".gradle",
    ".cache",
    "tmp",
    "temp",
    "out",
    ".output",
    "public",       # standalone public dirs are not projects
    "assets",
    "static",
    "media",
    "uploads",
}

# ── Non-project top-level directory names ────────────────────────────────────
# When scanning roots like E:\, any direct child whose name matches one of
# these patterns is skipped entirely (not recursed into as a project).
NON_PROJECT_ROOT_PATTERNS: List[re.Pattern] = [
    re.compile(r"^(movies?|films?|videos?|tv[\s_-]?shows?)$", re.I),
    re.compile(r"^(music|songs?|albums?|audio)$", re.I),
    re.compile(r"^(pictures?|photos?|images?|screenshots?)$", re.I),
    re.compile(r"^(downloads?)$", re.I),
    re.compile(r"^(documents?|docs?)$", re.I),
    re.compile(r"^(backups?|bak)$", re.I),
    re.compile(r"^(games?|gaming)$", re.I),
    re.compile(r"^(datasets?|data)$", re.I),
    re.compile(r"^(archives?|zips?|compressed)$", re.I),
    re.compile(r"^\$recycle\.bin$", re.I),
    re.compile(r"^system\s*volume\s*information$", re.I),
    re.compile(r"^windows$", re.I),
    re.compile(r"^program\s*files", re.I),
    re.compile(r"^users$", re.I),
    re.compile(r"^perflogs$", re.I),
    re.compile(r"^recovery$", re.I),
]

# Files explicitly never read or stored
SENSITIVE_FILENAMES: Set[str] = {
    ".env", ".env.local", ".env.production", ".env.development",
    ".env.staging", ".env.test", ".env.example",
    "secrets.json", "secrets.yaml", "secrets.yml",
    "credentials.json", "id_rsa", "id_rsa.pub",
    ".netrc", ".pgpass",
}

# Framework detection
FRAMEWORK_INDICATORS = {
    "next.js": ["next.config.js", "next.config.ts", "next.config.mjs"],
    "react": ["src/App.jsx", "src/App.tsx", "src/App.js"],
    "vue": ["vue.config.js", "nuxt.config.js"],
    "django": ["manage.py", "wsgi.py"],
    "flask": ["app.py", "wsgi.py"],
    "fastapi": ["main.py"],
    "express": ["app.js", "server.js", "index.js"],
    "vite": ["vite.config.js", "vite.config.ts", "vite.config.mjs"],
    "rust": ["Cargo.toml"],
    "java-spring": ["pom.xml", "build.gradle"],
    "php": ["composer.json"],
    "go": ["go.mod"],
    "ruby": ["Gemfile"],
}


def get_default_scan_locations() -> List[str]:
    """
    Return the two default scan locations for Windows.
    Detects the current user's Desktop path dynamically.
    Never hardcodes a username.
    """
    locations = []

    # Windows Desktop — resolve from USERPROFILE env var
    userprofile = os.environ.get("USERPROFILE", "")
    if not userprofile:
        # Fallback: use pathlib home directory
        userprofile = str(Path.home())

    desktop = str(Path(userprofile) / "Desktop")
    if Path(desktop).exists():
        locations.append(desktop)
    else:
        logger.warning(f"Desktop not found at: {desktop}")

    # E:\ drive
    e_drive = "E:\\"
    if Path(e_drive).exists():
        locations.append(e_drive)
    else:
        logger.warning("E:\\ drive not found — skipping default E drive location")

    return locations


def classify_location_source(local_path: str) -> str:
    """
    Classify a path as 'desktop', 'e_drive', or 'other'.
    Used for the location badge shown on project cards.
    """
    path = Path(local_path).resolve()
    path_str = str(path).lower()

    # Desktop check
    userprofile = os.environ.get("USERPROFILE", str(Path.home()))
    desktop = str(Path(userprofile) / "Desktop").lower()
    if path_str.startswith(desktop):
        return "desktop"

    # E:\ check
    if path_str.startswith("e:\\") or path_str.startswith("e:/"):
        return "e_drive"

    return "other"


def _is_non_project_root_dir(name: str) -> bool:
    """Return True if the directory name looks like a non-project folder."""
    for pattern in NON_PROJECT_ROOT_PATTERNS:
        if pattern.match(name):
            return True
    return False


@dataclass
class ScannedProject:
    """
    Metadata about a discovered local project.
    Never contains source code, env variables, or sensitive data.
    """
    folder_name: str
    local_path: str
    location_source: str = "other"   # 'desktop' | 'e_drive' | 'other'
    has_git: bool = False
    git_remote_url: str = ""
    git_remote_name: str = "origin"
    git_branch: str = ""
    git_head_commit: str = ""
    is_github_remote: bool = False    # remote is confirmed GitHub URL
    github_owner: str = ""
    github_repo_name: str = ""
    detected_frameworks: List[str] = field(default_factory=list)
    detected_languages: List[str] = field(default_factory=list)
    has_package_json: bool = False
    has_pyproject_toml: bool = False
    has_requirements_txt: bool = False
    has_manage_py: bool = False
    has_cargo_toml: bool = False
    has_pom_xml: bool = False
    has_build_gradle: bool = False
    has_composer_json: bool = False
    indicator_score: int = 0          # number of project indicators found


class LocalProjectScanner:
    """
    Scans configured Windows filesystem locations to discover projects.

    Design rules:
    - Only reads .git/config and .git/HEAD — never other file contents.
    - Never reads .env files or any sensitive config.
    - Never uploads source code.
    - Treats E:\\ as a root to recurse into, not as a project itself.
    - Skips non-project directories like Movies, Downloads, etc.
    """

    def __init__(
        self,
        root_directories: List[str],
        ignored_dirs: Optional[Set[str]] = None,
        max_depth: int = 6,
    ):
        self.root_directories = root_directories
        self.ignored_dirs = (ignored_dirs or set()) | DEFAULT_IGNORED_DIRS
        self.max_depth = max_depth

    def scan_all(self) -> List[ScannedProject]:
        """Scan all configured root directories and return discovered projects."""
        discovered: List[ScannedProject] = []
        seen_paths: Set[str] = set()

        for root_dir in self.root_directories:
            root_path = Path(root_dir)
            if not root_path.exists():
                logger.warning(f"Scanner: root directory does not exist: {root_dir}")
                continue
            if not root_path.is_dir():
                logger.warning(f"Scanner: not a directory: {root_dir}")
                continue

            logger.info(f"Scanner: scanning {root_dir}")
            results = self._scan_directory(root_path, depth=0, is_root=True)

            for project in results:
                canonical = str(Path(project.local_path).resolve())
                if canonical not in seen_paths:
                    seen_paths.add(canonical)
                    discovered.append(project)

        logger.info(f"Scanner: discovered {len(discovered)} projects across {len(self.root_directories)} location(s)")
        return discovered

    def scan_single_location(self, location: str) -> List[ScannedProject]:
        """Scan a single location and return projects found there."""
        scanner = LocalProjectScanner([location], self.ignored_dirs, self.max_depth)
        return scanner.scan_all()

    def _scan_directory(self, path: Path, depth: int, is_root: bool = False) -> List[ScannedProject]:
        """Recursively scan a directory for projects."""
        if depth > self.max_depth:
            return []

        try:
            entries = list(path.iterdir())
        except PermissionError:
            return []
        except OSError as e:
            logger.debug(f"Scanner: error reading {path}: {e}")
            return []

        entry_names = {e.name for e in entries if e.exists()}

        # Root directories (E:\, Desktop) are never themselves projects —
        # always recurse into them.
        if not is_root:
            indicator_matches = PROJECT_INDICATORS & entry_names
            if indicator_matches:
                project = self._build_project_metadata(path, entries, entry_names, indicator_matches)
                return [project]

        # Recurse into subdirectories
        projects: List[ScannedProject] = []
        for entry in entries:
            if not entry.is_dir():
                continue
            name = entry.name
            if name in self.ignored_dirs:
                continue
            if name.startswith("."):
                continue
            # Skip obviously non-project directories at the top levels
            if depth <= 1 and _is_non_project_root_dir(name):
                logger.debug(f"Scanner: skipping non-project dir: {entry}")
                continue
            sub = self._scan_directory(entry, depth + 1, is_root=False)
            projects.extend(sub)

        return projects

    def _build_project_metadata(
        self,
        path: Path,
        entries: List[Path],
        entry_names: Set[str],
        indicator_matches: Set[str],
    ) -> ScannedProject:
        """Build ScannedProject metadata. Never reads file contents beyond .git metadata."""

        project = ScannedProject(
            folder_name=path.name,
            local_path=str(path),
            location_source=classify_location_source(str(path)),
            indicator_score=len(indicator_matches),
        )

        # Boolean flags
        project.has_package_json = "package.json" in entry_names
        project.has_pyproject_toml = "pyproject.toml" in entry_names
        project.has_requirements_txt = "requirements.txt" in entry_names
        project.has_manage_py = "manage.py" in entry_names
        project.has_cargo_toml = "Cargo.toml" in entry_names
        project.has_pom_xml = "pom.xml" in entry_names
        project.has_build_gradle = "build.gradle" in entry_names
        project.has_composer_json = "composer.json" in entry_names

        # Git detection and metadata
        git_dir = path / ".git"
        if git_dir.exists():
            project.has_git = True
            self._read_git_metadata(path, project)

        # Framework and language detection
        project.detected_frameworks = self._detect_frameworks(path, entry_names)
        project.detected_languages = self._detect_languages(entry_names, project)

        return project

    def _read_git_metadata(self, project_path: Path, project: ScannedProject) -> None:
        """
        Read git metadata from .git/config and .git/HEAD.
        Only reads these two files — never any source code or .env files.
        """
        from apps.core.utils import parse_github_url, is_github_url

        try:
            git_config = project_path / ".git" / "config"
            if git_config.exists():
                # Safely read only the git config file
                content = git_config.read_text(encoding="utf-8", errors="ignore")
                remote_url = self._parse_git_remote(content, "origin")
                project.git_remote_url = remote_url

                # Check if remote is GitHub
                if remote_url and is_github_url(remote_url):
                    project.is_github_remote = True
                    parsed = parse_github_url(remote_url)
                    if parsed:
                        project.github_owner, project.github_repo_name = parsed

            head_file = project_path / ".git" / "HEAD"
            if head_file.exists():
                head_content = head_file.read_text(encoding="utf-8", errors="ignore").strip()
                if head_content.startswith("ref: refs/heads/"):
                    project.git_branch = head_content[len("ref: refs/heads/"):]
                elif len(head_content) == 40:
                    project.git_head_commit = head_content

            # Read HEAD commit hash from ref file
            if project.git_branch:
                ref_file = project_path / ".git" / "refs" / "heads" / project.git_branch
                if ref_file.exists():
                    project.git_head_commit = ref_file.read_text(
                        encoding="utf-8", errors="ignore"
                    ).strip()

        except (OSError, PermissionError) as e:
            logger.debug(f"Scanner: could not read git metadata for {project_path}: {e}")

    def _parse_git_remote(self, git_config_content: str, remote_name: str = "origin") -> str:
        """Parse git remote URL from .git/config file content."""
        in_target_remote = False
        for line in git_config_content.splitlines():
            stripped = line.strip()
            if stripped == f'[remote "{remote_name}"]':
                in_target_remote = True
                continue
            if in_target_remote:
                if stripped.startswith("["):
                    break
                if stripped.startswith("url =") or stripped.startswith("url="):
                    return stripped.split("=", 1)[1].strip()
        return ""

    def _detect_frameworks(self, project_path: Path, entry_names: Set[str]) -> List[str]:
        """Detect frameworks from file existence (no content reading)."""
        detected = []
        for framework, indicators in FRAMEWORK_INDICATORS.items():
            for indicator in indicators:
                if "/" in indicator:
                    if (project_path / indicator).exists():
                        detected.append(framework)
                        break
                elif indicator in entry_names:
                    detected.append(framework)
                    break
        return detected

    def _detect_languages(self, entry_names: Set[str], project: ScannedProject) -> List[str]:
        """Infer primary languages from detected indicator files."""
        languages = []
        if project.has_package_json:
            languages.append("JavaScript/TypeScript")
        if project.has_pyproject_toml or project.has_requirements_txt or project.has_manage_py:
            languages.append("Python")
        if project.has_cargo_toml:
            languages.append("Rust")
        if project.has_pom_xml or project.has_build_gradle:
            languages.append("Java/Kotlin")
        if project.has_composer_json:
            languages.append("PHP")
        if "go.mod" in entry_names:
            languages.append("Go")
        if "Gemfile" in entry_names:
            languages.append("Ruby")
        return languages
