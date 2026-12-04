"""
Tests for project ↔ GitHub repository matching logic.
"""

import pytest
from unittest.mock import MagicMock

from apps.github_integration.matching import (
    _compute_match,
    CONFIDENCE_HIGH,
    CONFIDENCE_MEDIUM,
    CONFIDENCE_LOW,
    CONFIDENCE_IGNORE,
)
from apps.core.utils import parse_github_url, calculate_name_similarity


class TestParseGitHubUrl:
    def test_https_with_git_extension(self):
        result = parse_github_url("https://github.com/testuser/my-repo.git")
        assert result == ("testuser", "my-repo")

    def test_https_without_git_extension(self):
        result = parse_github_url("https://github.com/testuser/my-repo")
        assert result == ("testuser", "my-repo")

    def test_ssh_format(self):
        result = parse_github_url("git@github.com:testuser/my-repo.git")
        assert result == ("testuser", "my-repo")

    def test_ssh_without_git(self):
        result = parse_github_url("git@github.com:testuser/my-repo")
        assert result == ("testuser", "my-repo")

    def test_non_github_url_returns_none(self):
        result = parse_github_url("https://gitlab.com/testuser/my-repo")
        assert result is None

    def test_empty_string_returns_none(self):
        result = parse_github_url("")
        assert result is None

    def test_none_returns_none(self):
        result = parse_github_url(None)
        assert result is None


class TestMatchComputation:
    def _make_source(self, git_remote_url="", folder_name="", has_git=True):
        source = MagicMock()
        source.git_remote_url = git_remote_url
        source.folder_name = folder_name
        source.has_git = has_git
        return source

    def _make_repo(self, owner="testuser", name="my-repo"):
        repo = MagicMock()
        repo.owner = owner
        repo.name = name
        repo.full_name = f"{owner}/{name}"
        return repo

    def _make_project(self, friendly_name="My Project"):
        project = MagicMock()
        project.friendly_name = friendly_name
        return project

    def test_exact_https_remote_match_is_100_confidence(self):
        source = self._make_source(
            git_remote_url="https://github.com/testuser/my-repo.git"
        )
        repo = self._make_repo(owner="testuser", name="my-repo")
        project = self._make_project()
        result = _compute_match(project, [source], repo)
        assert result is not None
        confidence, method, reason = result
        assert confidence == 1.0
        assert method == "git_remote_url"

    def test_ssh_remote_match_is_100_confidence(self):
        source = self._make_source(
            git_remote_url="git@github.com:testuser/my-repo.git"
        )
        repo = self._make_repo(owner="testuser", name="my-repo")
        project = self._make_project()
        result = _compute_match(project, [source], repo)
        assert result is not None
        assert result[0] == 1.0

    def test_case_insensitive_match(self):
        source = self._make_source(
            git_remote_url="https://github.com/TestUser/My-Repo.git"
        )
        repo = self._make_repo(owner="testuser", name="my-repo")
        project = self._make_project()
        result = _compute_match(project, [source], repo)
        assert result is not None
        assert result[0] >= 0.98

    def test_folder_name_match_with_git_is_medium_confidence(self):
        source = self._make_source(folder_name="my-repo", has_git=True, git_remote_url="")
        repo = self._make_repo(owner="testuser", name="my-repo")
        project = self._make_project("My Repo")
        result = _compute_match(project, [source], repo)
        assert result is not None
        confidence, _, _ = result
        assert confidence >= 0.5

    def test_different_owner_does_not_match(self):
        source = self._make_source(
            git_remote_url="https://github.com/otheruser/my-repo.git"
        )
        repo = self._make_repo(owner="testuser", name="my-repo")
        project = self._make_project()
        result = _compute_match(project, [source], repo)
        assert result is None

    def test_completely_different_names_returns_none(self):
        source = self._make_source(folder_name="xyz-proj", has_git=False, git_remote_url="")
        repo = self._make_repo(owner="testuser", name="completely-different-name")
        project = self._make_project("XYZ Project")
        result = _compute_match(project, [source], repo)
        # Should return None or very low confidence
        if result:
            assert result[0] < CONFIDENCE_IGNORE or result[0] < 0.3


class TestNameSimilarity:
    def test_identical_names_return_1(self):
        assert calculate_name_similarity("my-project", "my-project") == 1.0

    def test_different_separators_similar(self):
        score = calculate_name_similarity("my-project", "my_project")
        assert score > 0.7

    def test_completely_different_names(self):
        score = calculate_name_similarity("deepfake-detector", "portfolio-website")
        assert score < 0.4

    def test_empty_names(self):
        assert calculate_name_similarity("", "my-project") == 0.0
        assert calculate_name_similarity("my-project", "") == 0.0
