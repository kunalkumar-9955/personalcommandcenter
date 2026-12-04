"""
Tests for the local project scanner.
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from apps.scanner.scanner import LocalProjectScanner, ScannedProject, DEFAULT_IGNORED_DIRS


@pytest.fixture
def temp_project_dir():
    """Create a temporary directory with project structure."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


class TestLocalProjectScanner:
    def _create_project(self, base_dir: Path, name: str, files: list) -> Path:
        project_dir = base_dir / name
        project_dir.mkdir(parents=True)
        for filename in files:
            (project_dir / filename).touch()
        return project_dir

    def test_discovers_package_json_project(self, temp_project_dir):
        self._create_project(temp_project_dir, "my-webapp", ["package.json"])
        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 1
        assert results[0].folder_name == "my-webapp"
        assert results[0].has_package_json is True

    def test_discovers_python_project(self, temp_project_dir):
        self._create_project(temp_project_dir, "my-api", ["requirements.txt", "manage.py"])
        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 1
        assert results[0].has_requirements_txt is True
        assert results[0].has_manage_py is True

    def test_discovers_cargo_project(self, temp_project_dir):
        self._create_project(temp_project_dir, "my-rust-cli", ["Cargo.toml"])
        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 1
        assert results[0].has_cargo_toml is True

    def test_ignores_node_modules(self, temp_project_dir):
        project_dir = self._create_project(temp_project_dir, "webapp", ["package.json"])
        node_modules = project_dir / "node_modules" / "some-package"
        node_modules.mkdir(parents=True)
        (node_modules / "package.json").touch()

        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        # Should only find webapp, not the nested node_modules
        assert len(results) == 1
        assert results[0].folder_name == "webapp"

    def test_ignores_venv(self, temp_project_dir):
        project_dir = self._create_project(temp_project_dir, "my-django-app", ["manage.py"])
        venv_dir = project_dir / "venv"
        venv_dir.mkdir()
        (venv_dir / "pyproject.toml").touch()

        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 1
        assert results[0].folder_name == "my-django-app"

    def test_empty_directory_not_project(self, temp_project_dir):
        empty_dir = temp_project_dir / "random-folder"
        empty_dir.mkdir()
        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 0

    def test_nonexistent_root_directory_skipped(self):
        scanner = LocalProjectScanner(["/nonexistent/path/xyz"])
        results = scanner.scan_all()
        assert results == []

    def test_git_remote_parsed(self, temp_project_dir):
        project_dir = self._create_project(temp_project_dir, "my-project", ["package.json"])
        git_dir = project_dir / ".git"
        git_dir.mkdir()
        git_config = git_dir / "config"
        git_config.write_text(
            '[remote "origin"]\n\turl = https://github.com/testuser/my-project.git\n'
        )
        head_file = git_dir / "HEAD"
        head_file.write_text("ref: refs/heads/main\n")

        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 1
        assert results[0].has_git is True
        assert results[0].git_remote_url == "https://github.com/testuser/my-project.git"
        assert results[0].git_branch == "main"

    def test_ssh_git_remote_parsed(self, temp_project_dir):
        project_dir = self._create_project(temp_project_dir, "my-project", ["package.json"])
        git_dir = project_dir / ".git"
        git_dir.mkdir()
        (git_dir / "config").write_text(
            '[remote "origin"]\n\turl = git@github.com:testuser/my-project.git\n'
        )

        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert results[0].git_remote_url == "git@github.com:testuser/my-project.git"

    def test_multiple_projects_discovered(self, temp_project_dir):
        self._create_project(temp_project_dir, "project-a", ["package.json"])
        self._create_project(temp_project_dir, "project-b", ["requirements.txt"])
        self._create_project(temp_project_dir, "project-c", ["Cargo.toml"])

        scanner = LocalProjectScanner([str(temp_project_dir)])
        results = scanner.scan_all()
        assert len(results) == 3

    def test_max_depth_respected(self, temp_project_dir):
        deep_path = temp_project_dir / "a" / "b" / "c" / "d" / "e" / "f"
        deep_path.mkdir(parents=True)
        (deep_path / "package.json").touch()

        scanner = LocalProjectScanner([str(temp_project_dir)], max_depth=3)
        results = scanner.scan_all()
        assert len(results) == 0

    def test_deduplicate_same_path(self, temp_project_dir):
        self._create_project(temp_project_dir, "my-project", ["package.json"])
        scanner = LocalProjectScanner(
            [str(temp_project_dir), str(temp_project_dir)]
        )
        results = scanner.scan_all()
        assert len(results) == 1
