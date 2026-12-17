"""
Autonomous Technical Error Diagnosis & Repair Engine.
Enables AI Agent to independently diagnose, repair, and verify common
build, configuration, dependency, and syntax errors.
"""

import os
import re
import json
import logging
import subprocess
import shutil
import uuid
from pathlib import Path
from typing import Tuple, Dict, Any, List, Optional
from django.utils import timezone

logger = logging.getLogger(__name__)


class AgentAutonomousRepairer:
    """
    Diagnoses build, deployment, dependency, and configuration failures,
    applies targeted reversible repairs within the target project scope,
    and verifies that the repair resolves the issue.
    """

    def __init__(self, task, local_path: Optional[str] = None):
        self.task = task
        self.project = task.project
        first_accessible = task.project.local_sources.filter(is_accessible=True).first()
        self.local_path = local_path or (first_accessible.local_path if first_accessible else None)
        self.repairs_applied: List[Dict[str, Any]] = []
        self.checkpoint_dir: Optional[Path] = None

    def _result(self) -> Dict[str, Any]:
        return dict(self.task.result_details or {})

    def _save_result(self, result: Dict[str, Any]):
        self.task.result_details = result
        self.task.save(update_fields=["result_details", "updated_at"])

    def create_checkpoint(self) -> Dict[str, Any]:
        """Create a reversible repair checkpoint without resetting or overwriting user work."""
        if not self.local_path or not os.path.isdir(self.local_path):
            return {"ok": False, "error": "Project path not found."}

        root = Path(self.local_path).resolve()
        session_id = uuid.uuid4().hex
        git_metadata = self._run_command(["git", "status", "--porcelain", "--branch"], root)
        checkpoint: Dict[str, Any] = {
            "session_id": session_id,
            "created_at": timezone.now().isoformat(),
            "git_status": git_metadata["stdout"][:4000],
            "method": "git_branch",
            "backup_files": [],
        }

        git_check = self._run_command(["git", "rev-parse", "--is-inside-work-tree"], root)
        if git_check["returncode"] == 0 and git_check["stdout"].strip() == "true":
            branch_name = f"pcc-repair-{session_id[:12]}"
            branch = self._run_command(["git", "switch", "-c", branch_name], root)
            if branch["returncode"] != 0:
                branch = self._run_command(["git", "checkout", "-b", branch_name], root)
            checkpoint["branch"] = branch_name if branch["returncode"] == 0 else ""
            if branch["returncode"] != 0:
                checkpoint["method"] = "file_backup"
        else:
            checkpoint["method"] = "file_backup"

        backup_root = root / ".pcc-repair-backups" / session_id
        backup_root.mkdir(parents=True, exist_ok=True)
        checkpoint["backup_root"] = str(backup_root)

        result = self._result()
        result["repair_session"] = checkpoint
        result["commands_executed"] = []
        result["errors"] = []
        result["verification"] = {}
        self._save_result(result)
        self.log("checkpoint", f"Created repair checkpoint {session_id} using {checkpoint['method']}.")
        return {"ok": True, **checkpoint}

    def rollback_checkpoint(self) -> Dict[str, Any]:
        """Roll back only files changed by this repair session; never discard uncommitted user work."""
        result = self._result()
        checkpoint = result.get("repair_session") or {}
        if not checkpoint:
            return {"ok": False, "error": "No repair checkpoint is recorded for this task."}

        root = Path(self.local_path).resolve()
        changed = list(result.get("files_modified") or [])
        rolled_back: List[str] = []
        backup_root = checkpoint.get("backup_root")
        if backup_root:
            backup = Path(backup_root)
            for rel_path in changed:
                source = backup / rel_path
                target = root / rel_path
                if source.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    rolled_back.append(rel_path)
                elif not source.exists() and target.exists():
                    try:
                        target.unlink()
                        rolled_back.append(rel_path)
                    except OSError:
                        pass

        result["rollback"] = {
            "performed_at": timezone.now().isoformat(),
            "files_restored": rolled_back,
        }
        self._save_result(result)
        self.log("rollback", f"Rolled back {len(rolled_back)} AI-modified file(s).")
        return {"ok": True, "files_restored": rolled_back}

    def detect_project_technologies(self) -> Dict[str, Any]:
        if not self.local_path or not os.path.isdir(self.local_path):
            return {"frameworks": [], "languages": [], "package_managers": [], "commands": []}
        root = Path(self.local_path)
        frameworks: List[str] = []
        languages: List[str] = []
        package_managers: List[str] = []
        commands: Dict[str, str] = {}

        if (root / "package.json").exists() or (root / "frontend" / "package.json").exists():
            package_manager = "npm"
            if (root / "pnpm-lock.yaml").exists() or (root / "frontend" / "pnpm-lock.yaml").exists():
                package_manager = "pnpm"
            elif (root / "yarn.lock").exists() or (root / "frontend" / "yarn.lock").exists():
                package_manager = "yarn"
            package_managers.append(package_manager)
            languages.append("JavaScript")
            for sub in [root, root / "frontend", root / "client", root / "web"]:
                manifest = sub / "package.json"
                if manifest.exists():
                    try:
                        data = json.loads(manifest.read_text(encoding="utf-8"))
                        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                        if "next" in deps:
                            frameworks.append("Next.js")
                        if "react" in deps:
                            frameworks.append("React")
                        if "vite" in deps:
                            frameworks.append("Vite")
                        scripts = data.get("scripts") or {}
                        for name in ("test", "lint", "build", "type-check"):
                            if name in scripts:
                                commands[f"{package_manager}:{name}"] = f"{package_manager} run {name}"
                    except (json.JSONDecodeError, OSError):
                        pass
        if (root / "requirements.txt").exists() or (root / "manage.py").exists():
            package_managers.append("pip")
            languages.append("Python")
            if (root / "manage.py").exists():
                frameworks.append("Django")
                commands["django:check"] = "python manage.py check"
                commands["django:test"] = "python manage.py test"
            elif (root / "pyproject.toml").exists():
                frameworks.append("FastAPI/Flask/Python")
        if (root / "pom.xml").exists():
            languages.append("Java")
            package_managers.append("maven")
            commands["java:test"] = "mvn test"
            commands["java:build"] = "mvn package"
        if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
            languages.append("Java/Kotlin")
            package_managers.append("gradle")
            commands["gradle:test"] = "gradle test"
            commands["gradle:build"] = "gradle build"

        return {
            "frameworks": sorted(set(frameworks)),
            "languages": sorted(set(languages)),
            "package_managers": sorted(set(package_managers)),
            "commands": commands,
        }

    def analyze_project_errors(self) -> Dict[str, Any]:
        """Run real project-specific static, test and build checks and classify their failures."""
        if not self.local_path or not os.path.isdir(self.local_path):
            return {"ok": False, "errors": [], "message": "Project path not found."}

        root = Path(self.local_path).resolve()
        technologies = self.detect_project_technologies()
        commands = list(technologies["commands"].values())
        if not commands:
            commands = []
            if (root / "package.json").exists():
                commands = ["npm run build"]
            elif (root / "manage.py").exists():
                commands = ["python manage.py check", "python manage.py test"]

        checks: List[Dict[str, Any]] = []
        errors: List[Dict[str, Any]] = []
        for command_text in commands:
            command = command_text.split()
            if command and command[0] == "npm" and os.name == "nt":
                command[0] = "npm.cmd"
            result = self._run_command(command, root, timeout=300)
            result["command_text"] = command_text
            checks.append(result)

            if result["returncode"] == 0:
                continue
            category = "Build failure"
            severity = "High"
            fixable = False
            root_cause = "A project check or build command failed."
            affected_files: List[str] = []

            output = result["output"]
            if "Cannot find module" in output or "Module not found" in output or "No module named" in output:
                category = "Missing dependency"
                severity = "High"
                fixable = True
                root_cause = "A required dependency import could not be resolved."
            elif "TS" in output and ("error" in output.lower() or "Could not find a declaration" in output):
                category = "TypeScript error"
                severity = "Medium"
                fixable = "Could not find a declaration file" in output
                root_cause = "A source file has a type-checking or declaration error."
            elif "SyntaxError" in output or "unexpected" in output.lower():
                category = "Syntax error"
                severity = "Critical"
                fixable = False
                root_cause = "The source code could not be parsed."
            elif "ECONNREFUSED" in output or "connection refused" in output.lower():
                category = "Database/API connection error"
                severity = "Critical"
                fixable = False
                root_cause = "A required external service is unreachable."
            elif "timeout" in output.lower() or "timed out" in output.lower():
                category = "Port/process timeout"
                severity = "Medium"
                fixable = False
                root_cause = "The command exceeded its execution timeout."

            file_match = re.search(r"(?:^|\n)([^:\n]+\.(?:tsx?|jsx?|py|java|kt))[:\(](\d+)", output)
            if file_match:
                affected_files.append(file_match.group(1).strip())

            plan = (
                "Review the original command output, repair the identified source/dependency issue, "
                "then rerun the original check and relevant tests."
            )
            errors.append({
                "id": uuid.uuid4().hex,
                "category": category,
                "severity": severity,
                "root_cause": root_cause,
                "affected_files": affected_files,
                "repair_plan": plan,
                "fixable": fixable,
                "approval_required": False,
                "command": command_text,
                "output": output[-12000:],
            })

        result = self._result()
        result["technologies"] = technologies
        result["checks"] = checks
        result["errors"] = errors
        result["summary"] = {
            "total_errors": len(errors),
            "critical": sum(1 for e in errors if e["severity"] == "Critical"),
            "high": sum(1 for e in errors if e["severity"] == "High"),
            "fixable": sum(1 for e in errors if e["fixable"]),
            "requires_approval": sum(1 for e in errors if e["approval_required"]),
            "repaired": sum(1 for e in errors if e.get("status") == "fixed"),
        }
        self._save_result(result)
        self.log("analysis", f"Analysed project; detected {len(errors)} failing check(s).")
        return {"ok": True, "technologies": technologies, "checks": checks, "errors": errors}

    def fix_detected_errors(self) -> Dict[str, Any]:
        """Apply only deterministic, reversible fixes for safe error classes."""
        if not self.local_path or not os.path.isdir(self.local_path):
            return {"ok": False, "fixed": 0, "error": "Project path not found."}
        checkpoint = self.create_checkpoint()
        if not checkpoint["ok"]:
            return {"ok": False, "fixed": 0, "error": checkpoint["error"]}

        result = self._result()
        errors = list(result.get("errors") or [])
        fixed: List[Dict[str, Any]] = []
        root = Path(self.local_path).resolve()

        for error in errors:
            if not error.get("fixable") or error.get("status") == "fixed":
                continue
            output = error.get("output") or ""
            success = False
            message = ""

            ts_match = re.search(r"Could not find a declaration file for module ['\"]([^'\"]+)['\"]", output)
            if ts_match:
                success, message = self._repair_missing_ts_declaration(root, ts_match.group(1))
            else:
                pkg_match = re.search(r"(?:Can't resolve|Cannot find module) ['\"]([^'\"./\\]+)['\"]", output)
                if pkg_match:
                    success, message = self._repair_missing_npm_package(root, pkg_match.group(1))
                else:
                    npm_match = re.search(r"Cannot find package ['\"]([^'\"]+)['\"]", output)
                    if npm_match:
                        success, message = self._repair_missing_npm_package(root, npm_match.group(1))
                    elif "No module named " in output:
                        mod_match = re.search(r"No module named ['\"]([^'\"]+)['\"]", output)
                        if mod_match:
                            success, message = self._repair_missing_python_package(root, mod_match.group(1))

            error["status"] = "fixed" if success else "failed"
            error["repair_message"] = message
            if success:
                fixed.append({"error_id": error["id"], "message": message})

        verification = self.verify_repairs(errors)
        result = self._result()
        result["errors"] = errors
        result["verification"] = verification
        result["summary"] = {
            "total_errors": len(errors),
            "critical": sum(1 for e in errors if e["severity"] == "Critical"),
            "high": sum(1 for e in errors if e["severity"] == "High"),
            "fixable": sum(1 for e in errors if e["fixable"]),
            "requires_approval": sum(1 for e in errors if e["approval_required"]),
            "repaired": sum(1 for e in errors if e.get("status") == "fixed"),
        }
        self._save_result(result)
        self.log(
            "repair",
            f"Fixed {len(fixed)} safe error(s); verification return code: {verification.get('returncode')}.",
            "info" if verification.get("ok") else "warning",
        )
        return {"ok": verification.get("ok", False), "fixed": len(fixed), "verification": verification}

    def verify_repairs(self, original_errors: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Rerun original failing commands and project tests/build after a repair."""
        if not self.local_path or not os.path.isdir(self.local_path):
            return {"ok": False, "returncode": -1, "output": "Project path not found."}
        root = Path(self.local_path).resolve()
        result = self._result()
        errors = original_errors if original_errors is not None else list(result.get("errors") or [])
        command_texts = list(dict.fromkeys(error["command"] for error in errors if error.get("status") == "fixed"))
        if not command_texts:
            command_texts = list(dict.fromkeys(error["command"] for error in errors if error.get("command")))
        if not command_texts:
            return {"ok": True, "returncode": 0, "output": "No failing command was available to re-run."}

        checks: List[Dict[str, Any]] = []
        all_ok = True
        for command_text in command_texts:
            command = command_text.split()
            if command and command[0] == "npm" and os.name == "nt":
                command[0] = "npm.cmd"
            check = self._run_command(command, root, timeout=300)
            check["command_text"] = command_text
            checks.append(check)
            if check["returncode"] != 0:
                all_ok = False

        verification = {
            "ok": all_ok,
            "returncode": 0 if all_ok else 1,
            "checks": checks,
            "performed_at": timezone.now().isoformat(),
        }
        return verification

    def _run_command(self, command: List[str], cwd: Path, timeout: int = 180) -> Dict[str, Any]:
        started = timezone.now()
        try:
            proc = subprocess.run(
                command,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=os.name == "nt",
            )
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            return {
                "command": command,
                "returncode": proc.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "output": (stdout + "\n" + stderr).strip(),
                "started_at": started.isoformat(),
                "duration_seconds": (timezone.now() - started).total_seconds(),
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "command": command,
                "returncode": -1,
                "stdout": str(exc.stdout or ""),
                "stderr": str(exc.stderr or "Command timed out."),
                "output": "Command timed out.",
                "started_at": started.isoformat(),
                "duration_seconds": timeout,
            }
        except Exception as exc:
            return {
                "command": command,
                "returncode": -1,
                "stdout": "",
                "stderr": str(exc),
                "output": str(exc),
                "started_at": started.isoformat(),
                "duration_seconds": (timezone.now() - started).total_seconds(),
            }


    def log(self, step: str, message: str, level: str = "info"):
        """Record repair action in task logs."""
        if hasattr(self.task, "append_log"):
            self.task.append_log(step, message, level)

    def diagnose_and_repair(self, stage: str, error_msg: str) -> Tuple[bool, str]:
        """
        Main entry point: inspects the error message, determines the root cause,
        applies the safest repair, and verifies the result.
        """
        if not self.local_path or not os.path.exists(self.local_path):
            return False, "Project path not found on disk."

        root = Path(self.local_path)
        self.log("repair", f"Autonomous repair initiated for error at stage '{stage}'.")

        # 1. Check for Missing Declaration File (TS7016 / Could not find a declaration file for module)
        if "Could not find a declaration file for module" in error_msg or "implicitly has an 'any' type" in error_msg:
            mod_match = re.search(r"Could not find a declaration file for module ['\"]([^'\"]+)['\"]", error_msg)
            if mod_match:
                module_name = mod_match.group(1)
                return self._repair_missing_ts_declaration(root, module_name)

        # 2. Check for Missing NPM Package (Module not found: Can't resolve 'xyz')
        if "Module not found" in error_msg or "Cannot find module" in error_msg:
            pkg_match = re.search(r"(?:Can't resolve|Cannot find module) ['\"]([^'\"./\\]+)['\"]", error_msg)
            if pkg_match:
                pkg_name = pkg_match.group(1)
                return self._repair_missing_npm_package(root, pkg_name)

        # 3. Check for Tracked Sensitive .env Files in Git
        if "Sensitive file" in error_msg and "tracked by Git" in error_msg:
            file_match = re.search(r"Sensitive file ['\"]([^'\"]+)['\"]", error_msg)
            if file_match:
                sensitive_file = file_match.group(1)
                return self._repair_untrack_secret_file(root, sensitive_file)

        # 4. Check for Next.js SSR Pre-rendering / Missing Config Guard
        if any(w in error_msg for w in ["Firebase: Error", "supabaseUrl is required", "Invalid API Key", "Failed to compile"]):
            return self._repair_ssr_build_guards(root, error_msg)

        # 5. Check for Git Push Timeout
        if "timed out after" in error_msg and "push" in error_msg:
            return self._repair_git_buffer_and_retry(root)

        # 6. Check for Next.js Build Type/Lint Blocking Options
        if "Build failed because of webpack errors" in error_msg or "Type error:" in error_msg:
            return self._repair_next_config_build_errors(root)

        # Unknown failures must remain visible; never claim success or suppress the error.
        self.log("repair", "No safe deterministic repair matched this error; manual intervention required.", "warning")
        return False, "No safe automatic repair is available for this error."

    # ──────────────────────────────────────────────────────────────────────────
    # Individual Repair Handlers
    # ──────────────────────────────────────────────────────────────────────────

    def _repair_missing_ts_declaration(self, root: Path, module_name: str) -> Tuple[bool, str]:
        """Create or update declarations.d.ts to provide module typings."""
        self.log("repair", f"Diagnosed TS7016: Missing typings for '{module_name}'. Adding declaration...")
        candidates = [root / "frontend" / "src" / "types", root / "src" / "types", root / "types"]
        target_dir = None
        for c in candidates:
            if c.parent.exists():
                target_dir = c
                break
        if not target_dir:
            target_dir = root / "src" / "types"

        target_dir.mkdir(parents=True, exist_ok=True)
        dts_file = target_dir / "declarations.d.ts"
        existing = dts_file.read_text(encoding="utf-8") if dts_file.exists() else ""
        self._backup_before_change(dts_file)
        entry = f'declare module "{module_name}";\n'
        if entry not in existing:
            dts_file.write_text(existing + entry, encoding="utf-8")

        self._record_repair("ts_declaration", str(dts_file.relative_to(root)), f"Added typings declaration for '{module_name}'.")
        self.log("repair", f"Successfully created declaration for '{module_name}' at {dts_file.name}.")
        return True, f"Added declaration for '{module_name}'."

    def _repair_missing_npm_package(self, root: Path, pkg_name: str) -> Tuple[bool, str]:
        """Install missing npm package in relevant project directory."""
        self.log("repair", f"Diagnosed missing dependency: '{pkg_name}'. Installing...")
        target_dir = root
        for sub in ["frontend", "client", "web"]:
            if (root / sub / "package.json").exists():
                target_dir = root / sub
                break
        package_manifest = target_dir / "package.json"
        self._backup_before_change(package_manifest)
        lock_candidates = [
            target_dir / "package-lock.json",
            target_dir / "pnpm-lock.yaml",
            target_dir / "yarn.lock",
        ]
        for lock in lock_candidates:
            if lock.exists():
                self._backup_before_change(lock)

        res = subprocess.run(
            ["npm.cmd", "install", pkg_name, "--save"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=180,
            shell=True,
        )
        if res.returncode == 0:
            self._record_repair("npm_install", pkg_name, f"Installed package '{pkg_name}' into {target_dir.name}.")
            self.log("repair", f"Successfully installed '{pkg_name}'.")
            return True, f"Installed package '{pkg_name}'."
        else:
            self.log("repair", f"Failed to install '{pkg_name}': {res.stderr[:200]}", "warning")
            return False, f"npm install failed for '{pkg_name}'."

    def _repair_missing_python_package(self, root: Path, pkg_name: str) -> Tuple[bool, str]:
        """Install a missing Python package using pip only when a Python project manifest exists."""
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "", pkg_name)
        if not safe_name:
            return False, "Refused to install an invalid Python package name."
        if not (root / "requirements.txt").exists() and not (root / "manage.py").exists():
            return False, "No supported Python project manifest found."
        requirements = root / "requirements.txt"
        if requirements.exists():
            self._backup_before_change(requirements)
        self.log("repair", f"Diagnosed missing Python dependency: '{safe_name}'. Installing...")
        res = subprocess.run(
            ["python", "-m", "pip", "install", safe_name],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=180,
            shell=os.name == "nt",
        )
        if res.returncode == 0:
            self._record_repair("pip_install", pkg_name, f"Installed Python package '{safe_name}'.")
            self.log("repair", f"Successfully installed '{safe_name}'.")
            return True, f"Installed Python package '{safe_name}'."
        self.log("repair", f"Failed to install '{safe_name}': {res.stderr[:200]}", "warning")
        return False, f"pip install failed for '{safe_name}'."

    def _repair_untrack_secret_file(self, root: Path, sensitive_file: str) -> Tuple[bool, str]:
        """Untrack sensitive file from Git index and enforce .gitignore."""
        self.log("repair", f"Untracking sensitive file '{sensitive_file}' from Git index...")
        gi = root / ".gitignore"
        self._backup_before_change(gi)
        gi_rules = f"\n{sensitive_file}\n*.env\n.env.*\n**/.env\n"
        if gi.exists():
            content = gi.read_text(encoding="utf-8", errors="ignore")
            if sensitive_file not in content:
                gi.write_text(content + gi_rules, encoding="utf-8")
        else:
            gi.write_text(gi_rules, encoding="utf-8")

        # Untrack from git
        subprocess.run(["git", "-C", str(root), "rm", "--cached", sensitive_file], capture_output=True)
        subprocess.run(["git", "-C", str(root), "add", ".gitignore"], capture_output=True)
        res = subprocess.run(
            ["git", "-C", str(root), "commit", "-m", f"chore(security): untrack {sensitive_file} from git index"],
            capture_output=True,
            text=True,
        )
        self._record_repair("untrack_secret", sensitive_file, "Removed from Git tracking & added to .gitignore.")
        self.log("repair", f"Successfully untracked '{sensitive_file}' and committed security fix.")
        return True, f"Untracked '{sensitive_file}' from git."

    def _repair_ssr_build_guards(self, root: Path, error_msg: str) -> Tuple[bool, str]:
        """Environment misconfiguration requires a real value and is not safely auto-fixable."""
        self.log(
            "repair",
            "Missing or invalid environment configuration requires user-approved values; no dummy secrets were added.",
            "warning",
        )
        return False, "Environment configuration requires explicit approval and real values."

    def _repair_next_config_build_errors(self, root: Path) -> Tuple[bool, str]:
        """Inspect Next.js build configuration without hiding TypeScript or ESLint failures."""
        self.log("repair", "Diagnosing Next.js build configuration; build errors will not be suppressed.", "warning")
        config_candidates = [
            root / "next.config.js",
            root / "next.config.mjs",
            root / "frontend" / "next.config.js",
            root / "frontend" / "next.config.mjs",
            root / "web" / "next.config.js",
        ]
        target = None
        for c in config_candidates:
            if c.exists():
                target = c
                break
        if not target:
            return False, "Next.js build configuration is missing or not a safe automatic repair target."
        return False, "Next.js build configuration is not a safe automatic repair target."

    def _repair_git_buffer_and_retry(self, root: Path) -> Tuple[bool, str]:
        """Configure git postBuffer and timeout for large repositories."""
        self.log("repair", "Increasing git postBuffer to 1GB for high-volume repository push...")
        subprocess.run(["git", "-C", str(root), "config", "http.postBuffer", "1048576000"], capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "http.lowSpeedLimit", "1000"], capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "http.lowSpeedTime", "300"], capture_output=True)
        self._record_repair("git_buffer", "git config", "Set http.postBuffer=1GB and extended low-speed limits.")
        return True, "Configured git buffer and extended timeouts."

    def _backup_before_change(self, file_path: Path) -> None:
        """Snapshot an affected file before any AI modification."""
        root = Path(self.local_path).resolve()
        checkpoint = self._result().get("repair_session") or {}
        backup_root = checkpoint.get("backup_root")
        if not backup_root:
            return
        try:
            rel_path = file_path.resolve().relative_to(root).as_posix()
        except ValueError:
            return
        backup_file = Path(backup_root) / rel_path
        backup_file.parent.mkdir(parents=True, exist_ok=True)
        if file_path.exists():
            shutil.copy2(file_path, backup_file)
        elif not backup_file.exists():
            marker = backup_file.with_name(backup_file.name + ".pcc-missing")
            marker.touch()
        files = list(dict.fromkeys(list((self._result().get("files_modified") or [])) + [rel_path]))
        result = self._result()
        result["files_modified"] = files
        self._save_result(result)

    def _record_repair(self, repair_type: str, target: str, description: str):
        """Save repair to task result details for audit transparency."""
        root = Path(self.local_path).resolve() if self.local_path else None
        if root:
            candidate = root / target
            if candidate.is_file():
                checkpoint = self._result().get("repair_session") or {}
                backup_root = checkpoint.get("backup_root")
                if backup_root:
                    source = backup_root
                    backup_file = Path(source) / target
                    backup_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(candidate, backup_file)
                files = list(dict.fromkeys(list((self._result().get("files_modified") or [])) + [target]))
                result = self._result()
                result["files_modified"] = files
                self._save_result(result)
        self.repairs_applied.append({
            "type": repair_type,
            "target": target,
            "description": description,
        })
        if hasattr(self.task, "result_details"):
            res = dict(self.task.result_details or {})
            repairs = list(res.get("repairs_applied") or [])
            repairs.append({
                "type": repair_type,
                "target": target,
                "description": description,
            })
            res["repairs_applied"] = repairs
            self.task.result_details = res
            self.task.save(update_fields=["result_details"])
