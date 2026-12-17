"""
Part B: Technical Project Classification Engine.

Classifies projects based on actual repository/local files, dependencies,
topics, README text, and deployment metadata rather than folder names alone.

Respects manual overrides (Project.classification_is_manual == True).
"""

import json
import os
import re
from typing import Dict, List, Optional, Tuple

from apps.projects.models import NON_TECHNICAL_CLASSIFICATIONS, Project, TechnicalClassification

SKIP_WALK_DIRS = {
    "node_modules",
    ".git",
    "venv",
    ".venv",
    "env",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "out",
    "coverage",
    ".pytest_cache",
    ".idea",
    ".vscode",
}

ACADEMIC_NAME_TERMS = {
    "assignment",
    "homework",
    "coursework",
    "syllabus",
    "semester",
    "lab-",
    "lab_",
    "practical",
    "submission",
    "university",
    "college",
    "btech",
    "mca",
    "bca",
    "cs101",
    "experiment",
}

DOC_EXTENSIONS = {".md", ".txt", ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".rst", ".adoc"}
IMAGE_ASSET_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".bmp"}
MEDIA_DATA_EXTENSIONS = {".csv", ".xlsx", ".xls", ".parquet", ".tsv", ".zip", ".mp4", ".mp3"}
SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".swift",
    ".dart",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".html",
    ".css",
    ".scss",
    ".sql",
    ".sh",
    ".ps1",
}

AI_ML_KEYWORDS = {
    "tensorflow",
    "pytorch",
    "torch",
    "keras",
    "transformers",
    "huggingface",
    "langchain",
    "openai",
    "gemini",
    "ollama",
    "scikit-learn",
    "sklearn",
    "xgboost",
    "lightgbm",
    "yolov",
    "opencv",
    "mediapipe",
    "chromadb",
    "faiss",
    "rag",
    "llm",
    "machine-learning",
    "machine learning",
    "deep-learning",
    "deep learning",
    "neural-network",
    "computer-vision",
    "nlp",
    "chatbot",
    "recommender",
    "prediction",
}

DATA_SCIENCE_KEYWORDS = {
    "pandas",
    "numpy",
    "matplotlib",
    "seaborn",
    "plotly",
    "jupyter",
    "eda",
    "data-analysis",
    "data analysis",
    "data-science",
    "data science",
    "kaggle",
    "powerbi",
    "tableau",
}

MOBILE_PACKAGES = {
    "react-native",
    "expo",
    "expo-router",
    "@react-navigation/native",
    "flutter",
    "capacitor",
    "ionic",
}

WEB_FRONTEND_PACKAGES = {
    "next",
    "react",
    "react-dom",
    "vite",
    "vue",
    "nuxt",
    "@angular/core",
    "svelte",
    "tailwindcss",
    "astro",
}

BACKEND_PACKAGES = {
    "django",
    "djangorestframework",
    "fastapi",
    "flask",
    "uvicorn",
    "gunicorn",
    "express",
    "@nestjs/core",
    "fastify",
    "koa",
    "spring-boot",
}


def _scan_local_source_tree(local_path: str, max_files: int = 250) -> Tuple[List[str], str, str]:
    """
    Walk a local folder up to max_files to gather real file paths and key manifest snippets.
    Returns (relative_file_paths, manifests_text, readme_text).
    """
    if not local_path or not os.path.isdir(local_path):
        return [], "", ""

    rel_paths: List[str] = []
    manifest_chunks: List[str] = []
    readme_text = ""

    for root, dirs, files in os.walk(local_path):
        dirs[:] = [d for d in dirs if d not in SKIP_WALK_DIRS]
        for fname in files:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, local_path).replace("\\", "/")
            rel_paths.append(rel)

            lower = fname.lower()
            if lower in (
                "package.json",
                "requirements.txt",
                "pyproject.toml",
                "pubspec.yaml",
                "go.mod",
                "cargo.toml",
                "pom.xml",
            ):
                try:
                    with open(full, "r", encoding="utf-8", errors="ignore") as f:
                        manifest_chunks.append(f.read(8192))
                except Exception:
                    pass
            elif lower.startswith("readme") and not readme_text:
                try:
                    with open(full, "r", encoding="utf-8", errors="ignore") as f:
                        readme_text = f.read(8192)
                except Exception:
                    pass

            if len(rel_paths) >= max_files:
                return rel_paths, "\n".join(manifest_chunks), readme_text

    return rel_paths, "\n".join(manifest_chunks), readme_text


def _read_github_manifests(repo_full_name: str, repo_files: List[str]) -> str:
    """Best-effort fetch omitted — caller may optionally pass manifest text; safely inspect paths."""
    return ""


def _count_extensions(paths: List[str]) -> Dict[str, int]:
    counts = {
        "source": 0,
        "notebooks": 0,
        "docs": 0,
        "images": 0,
        "media_data": 0,
        "total": len(paths),
    }
    for p in paths:
        lower = p.lower()
        _, ext = os.path.splitext(lower)
        if ext == ".ipynb":
            counts["notebooks"] += 1
        elif ext in SOURCE_EXTENSIONS:
            counts["source"] += 1
        elif ext in DOC_EXTENSIONS:
            counts["docs"] += 1
        elif ext in IMAGE_ASSET_EXTENSIONS:
            counts["images"] += 1
        elif ext in MEDIA_DATA_EXTENSIONS:
            counts["media_data"] += 1
    return counts


def classify_project(
    project: Project,
    repo_files: Optional[List[str]] = None,
    readme_text: str = "",
    manifest_text: str = "",
    force: bool = False,
) -> Dict[str, object]:
    """
    Classify `project` into one of `TechnicalClassification` categories based on real files,
    manifests, GitHub repository metadata, and deployments.
    Never overwrites manual classifications unless force=True.
    """
    if project.classification_is_manual and not force:
        return {
            "classification": project.technical_classification,
            "is_technical": project.is_technical,
            "confidence": project.classification_confidence,
            "reason": project.classification_reason,
            "skipped_manual": True,
        }

    all_paths: List[str] = list(repo_files or [])
    local_manifest_text = manifest_text or ""
    local_readme = readme_text or ""

    for src in project.local_sources.all():
        l_paths, l_manifest, l_readme = _scan_local_source_tree(src.local_path)
        all_paths.extend(l_paths)
        if l_manifest:
            local_manifest_text += "\n" + l_manifest
        if l_readme and not local_readme:
            local_readme = l_readme

    all_paths_lower = [p.lower() for p in all_paths]
    basenames = {os.path.basename(p) for p in all_paths_lower}

    repos = list(project.github_repositories.all())
    primary_repo = repos[0] if repos else None
    from apps.deployments.models import DeploymentRecord

    has_deployments = (
        project.deployments.filter(is_active=True).exists()
        or DeploymentRecord.objects.filter(deployment__project=project).exists()
    )

    language = (primary_repo.primary_language if primary_repo else "") or ""
    topics = (primary_repo.topics if primary_repo and isinstance(primary_repo.topics, list) else []) or []
    repo_desc = (primary_repo.description if primary_repo else "") or ""

    combined_text = " ".join(
        [
            project.friendly_name or "",
            repo_desc,
            " ".join(str(t) for t in topics),
            local_manifest_text,
            local_readme[:4000],
            " ".join(all_paths_lower[:120]),
        ]
    ).lower()

    ext_counts = _count_extensions(all_paths_lower)

    has_package_json = "package.json" in basenames
    has_py_manifest = bool(
        {"requirements.txt", "pyproject.toml", "setup.py", "pipfile"} & basenames
    )
    has_mobile_files = (
        "pubspec.yaml" in basenames
        or "androidmanifest.xml" in basenames
        or any(p.endswith(".xcodeproj") or p.endswith(".gradle") or p.endswith(".dart") for p in all_paths_lower)
        or any(pkg in local_manifest_text.lower() for pkg in MOBILE_PACKAGES)
    )
    has_backend_manifest = (
        "manage.py" in basenames
        or any(pkg in local_manifest_text.lower() for pkg in BACKEND_PACKAGES)
        or "fastapi" in combined_text
        or "djangorestframework" in combined_text
    )
    has_frontend_manifest = (
        any(pkg in local_manifest_text.lower() for pkg in WEB_FRONTEND_PACKAGES)
        or any(
            fn in basenames
            for fn in ("next.config.js", "next.config.mjs", "next.config.ts", "vite.config.ts", "vite.config.js")
        )
    )

    classification = TechnicalClassification.NEEDS_REVIEW
    confidence = 0.5
    reason = ""

    # 1. Documentation / Notes vs Non-Technical when no actual software source code exists
    if all_paths_lower and ext_counts["source"] == 0 and ext_counts["notebooks"] == 0:
        if ext_counts["docs"] > 0:
            classification = TechnicalClassification.DOCUMENTATION_NOTES
            confidence = 0.9
            reason = f"Contains only documentation/note files ({ext_counts['docs']} doc files, no source code)."
        elif ext_counts["images"] + ext_counts["media_data"] > 0:
            classification = TechnicalClassification.NON_TECHNICAL
            confidence = 0.88
            reason = "Contains only static media/data files with no application source code."
        else:
            classification = TechnicalClassification.NEEDS_REVIEW
            confidence = 0.45
            reason = "Insufficient source or documentation files to classify automatically."

    # 2. College / Academic assignment (only if academic evidence + NOT a deployed production app)
    elif (
        any(term in (project.friendly_name or "").lower() or term in repo_desc.lower() for term in ACADEMIC_NAME_TERMS)
        and not has_deployments
        and not has_frontend_manifest
        and ext_counts["total"] < 35
    ):
        classification = TechnicalClassification.COLLEGE_ASSIGNMENT
        confidence = 0.8
        reason = "Academic/coursework keywords in repository metadata without production app manifests or live deployments."

    # 3. Mobile Application
    elif has_mobile_files:
        classification = TechnicalClassification.MOBILE_APPLICATION
        confidence = 0.9
        reason = "Detected mobile application files/dependencies (Flutter/React Native/Android/iOS)."

    # 4. AI / ML Project
    elif (
        sum(1 for kw in AI_ML_KEYWORDS if kw in combined_text) >= 2
        or (
            any(kw in combined_text for kw in ("pytorch", "tensorflow", "langchain", "huggingface", "scikit-learn", "yolov", "rag", "llm"))
        )
    ) and (ext_counts["source"] > 0 or ext_counts["notebooks"] > 0 or language.lower() in ("python", "jupyter notebook", "typescript")):
        classification = TechnicalClassification.AI_ML_PROJECT
        confidence = 0.85
        reason = "Detected AI/ML frameworks, libraries, or model pipeline artifacts in code/manifests."

    # 5. Data Science Project (Jupyter / Python analytics)
    elif (
        ext_counts["notebooks"] >= 1
        and not has_frontend_manifest
        and not has_backend_manifest
    ) or (
        sum(1 for kw in DATA_SCIENCE_KEYWORDS if kw in combined_text) >= 2
        and not has_frontend_manifest
    ):
        classification = TechnicalClassification.DATA_SCIENCE_PROJECT
        confidence = 0.82
        reason = f"Detected data analysis artifacts ({ext_counts['notebooks']} notebooks / data science libraries)."

    # 6. Web Application (frontend or full-stack with web UI manifests / HTML+JS+Vercel deployment)
    elif (
        has_frontend_manifest
        or ("index.html" in basenames and (language.lower() in ("html", "css", "javascript", "typescript") or has_package_json))
        or (has_deployments and language.lower() in ("typescript", "javascript", "html", "css"))
    ):
        classification = TechnicalClassification.WEB_APPLICATION
        confidence = 0.88
        reason = "Detected web frontend framework, browser bundle files, or web deployment setup."

    # 7. Backend API Project
    elif has_backend_manifest and not has_frontend_manifest:
        classification = TechnicalClassification.BACKEND_API_PROJECT
        confidence = 0.86
        reason = "Detected backend server/API framework without frontend UI bundle."

    # 8. Developer Tool / CLI / Library / Extension
    elif (
        "manifest.json" in basenames and any(p.endswith(".js") or p.endswith(".ts") for p in all_paths_lower)
    ) or (
        any(kw in combined_text for kw in ("cli", "chrome extension", "vscode", "automation script", "scraper", "bot"))
        and ext_counts["source"] > 0
    ):
        classification = TechnicalClassification.DEVELOPER_TOOL
        confidence = 0.78
        reason = "Detected CLI, browser extension, bot, or developer utility codebase."

    # 9. General Software Project when real source code/language is verified
    elif (
        ext_counts["source"] > 0
        or has_package_json
        or has_py_manifest
        or "dockerfile" in basenames
        or language.lower() in ("python", "typescript", "javascript", "go", "rust", "java", "c++", "c#", "c", "php", "ruby")
    ):
        classification = TechnicalClassification.SOFTWARE_PROJECT
        confidence = 0.75
        reason = f"Verified software source files ({ext_counts['source']} files, primary language: {language or 'mixed'})."

    # 10. GitHub metadata fallback if tree was empty/unfetched
    elif primary_repo and not all_paths_lower:
        if "assignment" in project.friendly_name.lower() or "notes" in project.friendly_name.lower():
            classification = TechnicalClassification.NEEDS_REVIEW
            confidence = 0.4
            reason = "Repository tree not yet inspected; flagged for review before assuming technical status."
        elif language:
            classification = TechnicalClassification.SOFTWARE_PROJECT
            confidence = 0.6
            reason = f"Classified from repository primary language ({language}); tree details pending."
        else:
            classification = TechnicalClassification.NEEDS_REVIEW
            confidence = 0.35
            reason = "No programming language or file tree inspected yet."
    else:
        classification = TechnicalClassification.NEEDS_REVIEW
        confidence = 0.4
        reason = "Unclear repository structure; flagged for manual classification review."

    is_technical = classification not in NON_TECHNICAL_CLASSIFICATIONS and (
        classification != TechnicalClassification.NEEDS_REVIEW
    )

    project.technical_classification = classification
    project.classification_confidence = confidence
    project.classification_reason = reason
    project.is_technical = is_technical
    project.save(
        update_fields=[
            "technical_classification",
            "classification_confidence",
            "classification_reason",
            "is_technical",
            "updated_at",
        ]
    )

    return {
        "classification": classification,
        "is_technical": is_technical,
        "confidence": confidence,
        "reason": reason,
        "skipped_manual": False,
    }
