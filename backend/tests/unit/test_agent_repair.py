from types import SimpleNamespace

from apps.agent.repair import AgentAutonomousRepairer


class _EmptyLocalSources:
    def filter(self, **kwargs):
        return self

    def first(self):
        return None


def _task(tmp_path):
    project = SimpleNamespace(
        friendly_name="Repair Test",
        local_sources=_EmptyLocalSources(),
    )
    task = SimpleNamespace(
        project=project,
        result_details={},
        save=lambda **kwargs: None,
        append_log=lambda *args, **kwargs: None,
    )
    return task


def test_detect_project_technologies(tmp_path):
    (tmp_path / "package.json").write_text(
        '{"dependencies":{"next":"14.2.15","react":"18.3.1"},"scripts":{"build":"next build","test":"vitest"}}',
        encoding="utf-8",
    )

    repairer = AgentAutonomousRepairer(_task(tmp_path), str(tmp_path))
    technologies = repairer.detect_project_technologies()

    assert "Next.js" in technologies["frameworks"]
    assert "React" in technologies["frameworks"]
    assert "JavaScript" in technologies["languages"]
    assert "npm:build" in technologies["commands"]


def test_missing_nextjs_config_is_not_hidden(tmp_path):
    repairer = AgentAutonomousRepairer(_task(tmp_path), str(tmp_path))

    repaired, message = repairer._repair_next_config_build_errors(tmp_path)

    assert repaired is False
    assert "not a safe automatic repair target" in message


def test_checkpoint_and_missing_file_marker_can_rollback(tmp_path):
    task = _task(tmp_path)
    repairer = AgentAutonomousRepairer(task, str(tmp_path))
    checkpoint = repairer.create_checkpoint()

    assert checkpoint["ok"] is True
    new_file = tmp_path / "new_repair_file.txt"
    repairer._backup_before_change(new_file)
    new_file.write_text("changed", encoding="utf-8")
    result = repairer._result()
    result["files_modified"] = ["new_repair_file.txt"]
    repairer._save_result(result)

    rollback = repairer.rollback_checkpoint()

    assert rollback["ok"] is True
    assert "new_repair_file.txt" in rollback["files_restored"]
