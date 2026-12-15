from __future__ import annotations

import re
import unittest
from pathlib import Path


class MCPPackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sidecar_spec = Path("packaging/mcp_sidecar.spec").read_text(
            encoding="utf-8"
        )
        cls.windows_dev = Path("build_windows_dist.cmd").read_text(
            encoding="utf-8-sig"
        )
        cls.windows_installer = Path("build_windows_installer.ps1").read_text(
            encoding="utf-8-sig"
        )
        cls.windows_portable = Path("build_portable_release.ps1").read_text(
            encoding="utf-8-sig"
        )
        cls.macos_build = Path("build_macos.sh").read_text(encoding="utf-8")
        cls.macos_spec = Path("packaging/desktop_macos.spec").read_text(
            encoding="utf-8"
        )
        cls.macos_requirements = Path("requirements-macos.txt").read_text(
            encoding="utf-8"
        )
        cls.sidecar_smoke = Path("tools/smoke_mcp_sidecar.py").read_text(
            encoding="utf-8"
        )
        cls.windows_workflow = Path(
            ".github/workflows/windows-release-smoke.yml"
        ).read_text(encoding="utf-8")
        cls.codex_guide = Path("docs/CODEX_MCP.md").read_text(encoding="utf-8")

    def test_sidecar_is_an_independent_console_onefile_build(self) -> None:
        self.assertIn("mefinder_mcp.py", self.sidecar_spec)
        self.assertIn('name="MEFinderMCP"', self.sidecar_spec)
        self.assertIn("console=True", self.sidecar_spec)
        self.assertIn("v0.5.1-mcp-v1-tools.json", self.sidecar_spec)
        self.assertNotIn("COLLECT(", self.sidecar_spec)

    def test_windows_builds_require_and_smoke_two_executables(self) -> None:
        for script in (
            self.windows_dev,
            self.windows_installer,
            self.windows_portable,
        ):
            self.assertIn(r"packaging\mcp_sidecar.spec", script)
            self.assertIn("MEFinderMCP.exe", script)
            self.assertIn("tools.smoke_mcp_sidecar", script)

        self.assertIn("must contain exactly two executables", self.windows_installer)

    def test_release_gates_run_the_whole_test_suite(self) -> None:
        # 每份发布脚本都用 `unittest discover` 跑整套 tests/，因此不必再逐个断言
        # 具体测试模块出现在脚本里——新增测试会自动纳入门禁。
        for script in (
            self.windows_dev,
            self.windows_installer,
            self.windows_portable,
            self.macos_build,
        ):
            self.assertIn("unittest discover -t . -s tests", script)

    def test_macos_bundle_contains_signed_smoked_sidecar_and_licenses(self) -> None:
        self.assertIn("packaging/mcp_sidecar.spec", self.macos_build)
        self.assertIn("Contents/MacOS/MEFinderMCP", self.macos_build)
        self.assertIn("tools.smoke_mcp_sidecar", self.macos_build)
        self.assertIn('codesign "${MEFINDER_CODESIGN_ARGS[@]}" "$1"', self.macos_build)
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt", "THIRD_PARTY_LICENSES"):
            self.assertIn(name, self.macos_spec)
        self.assertIn("local_ocr_manifest.json", self.macos_spec)
        self.assertIn(
            'cryptography==46.0.3; platform_machine == "x86_64"',
            self.macos_requirements,
        )

    def test_install_paths_and_portable_move_are_documented(self) -> None:
        self.assertIn(
            r"%LOCALAPPDATA%\Programs\MEFinder\MEFinderMCP.exe",
            self.codex_guide,
        )
        self.assertIn(
            "/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP",
            self.codex_guide,
        )
        self.assertIn("移动绿色版目录", self.codex_guide)
        self.assertIn("command not found", self.codex_guide)

    def test_windows_release_job_enables_utf8_for_chinese_fixtures(self) -> None:
        self.assertRegex(
            self.windows_workflow,
            r'(?m)^    env:\n      PYTHONUTF8: "1"$',
        )

    def test_windows_hosted_release_gate_covers_distribution_lifecycle(self) -> None:
        self.assertIn("windows-2022", self.windows_workflow)
        self.assertIn("build_windows_installer.ps1", self.windows_workflow)
        self.assertIn("build_portable_release.ps1", self.windows_workflow)
        self.assertIn(
            "jrsoftware/issrc/is-6_7_1/Files/Languages/Unofficial/ChineseSimplified.isl",
            self.windows_workflow,
        )
        self.assertIn(
            "7d544b9bb1d142cfa11f2e5d3cc8abe2e55f8e066c5124e3772675aa236e1278",
            self.windows_workflow,
        )
        self.assertIn(
            'Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\\ISCC.exe"',
            self.windows_workflow,
        )
        self.assertIn("gh release download v0.4.9", self.windows_workflow)
        self.assertIn("upgrade-sentinel.txt", self.windows_workflow)
        self.assertIn("unins000.exe", self.windows_workflow)
        self.assertIn("portable-moved", self.windows_workflow)
        self.assertIn('nargs="?"', self.sidecar_smoke)

    def _assert_windows_release_gate_uses_source_version(self, workflow: str) -> None:
        self.assertIn(
            "from src.me_finder import __version__; print(__version__)", workflow
        )
        self.assertIn('"PACKAGE_PREFIX=MEFinder-v$version-windows"', workflow)
        # Only the historical installer download/path declarations may be pinned.
        # Match the complete lines (including multiplicity), not just filenames:
        # a candidate accidentally pinned to either baseline must also fail.
        literal_packages = [
            line.strip()
            for line in workflow.splitlines()
            if re.search(r"MEFinder-v[0-9.]+-windows-(?:setup\.exe|portable\.zip)", line)
        ]
        self.assertCountEqual(
            literal_packages,
            [
                '--pattern "MEFinder-v0.4.9-windows-setup.exe" `',
                '$oldInstaller = Join-Path $oldRelease "MEFinder-v0.4.9-windows-setup.exe"',
                '$assetName = "MEFinder-v0.6.9-windows-setup.exe"',
            ],
        )
        self.assertIn(
            r'$newInstaller = Resolve-Path "release\${env:PACKAGE_PREFIX}-setup.exe"',
            workflow,
        )
        self.assertIn(
            r'$candidate = (Resolve-Path "release\${env:PACKAGE_PREFIX}-setup.exe").Path',
            workflow,
        )
        self.assertIn(r"release\${env:PACKAGE_PREFIX}-portable.zip", workflow)
        self.assertIn(' -Filter "${env:PACKAGE_PREFIX}-portable"', workflow)
        for suffix in (
            "setup.exe", "setup.exe.sha256.txt", "portable.zip", "portable.zip.sha256.txt"
        ):
            self.assertIn("release/${{ env.PACKAGE_PREFIX }}-" + suffix, workflow)
        self.assertIn('prefix="release/MEFinder-${TAG}-windows"', workflow)

    def test_windows_release_gate_uses_checked_out_source_version(self) -> None:
        self._assert_windows_release_gate_uses_source_version(self.windows_workflow)

    def test_windows_release_gate_rejects_fixed_candidate_packages(self) -> None:
        mutations = (
            (
                r'$newInstaller = Resolve-Path "release\${env:PACKAGE_PREFIX}-setup.exe"',
                r'$newInstaller = Resolve-Path "release\MEFinder-v0.4.9-windows-setup.exe"',
            ),
            (
                r'$candidate = (Resolve-Path "release\${env:PACKAGE_PREFIX}-setup.exe").Path',
                r'$candidate = (Resolve-Path "release\MEFinder-v0.6.9-windows-setup.exe").Path',
            ),
            (
                r'release\${env:PACKAGE_PREFIX}-portable.zip',
                r'release\MEFinder-v0.7.0-windows-portable.zip',
            ),
            (
                "release/${{ env.PACKAGE_PREFIX }}-setup.exe.sha256.txt",
                "release/MEFinder-v0.7.0-windows-setup.exe.sha256.txt",
            ),
            (
                'prefix="release/MEFinder-${TAG}-windows"',
                'prefix="release/MEFinder-v0.7.0-windows"',
            ),
            (
                '"PACKAGE_PREFIX=MEFinder-v$version-windows"',
                '"PACKAGE_PREFIX=MEFinder-v0.7.0-windows"',
            ),
            (
                '$assetName = "MEFinder-v0.6.9-windows-setup.exe"',
                '$assetName = "MEFinder-v0.7.0-windows-setup.exe"',
            ),
            (
                '$assetName = "MEFinder-v0.6.9-windows-setup.exe"',
                '$assetName = "MEFinder-v0.6.9-windows-setup.exe"\n'
                '          $unexpected = "MEFinder-v0.6.9-windows-setup.exe"',
            ),
        )
        for original, replacement in mutations:
            with self.subTest(replacement=replacement):
                self.assertIn(original, self.windows_workflow)
                workflow = self.windows_workflow.replace(original, replacement, 1)
                self.assertNotEqual(workflow, self.windows_workflow)
                with self.assertRaises(AssertionError):
                    self._assert_windows_release_gate_uses_source_version(workflow)

    def test_windows_release_gate_only_uploads_to_draft_when_opted_in(self) -> None:
        self.assertRegex(
            self.windows_workflow,
            r"(?m)^      upload_to_draft:\n        description: .+\n"
            r"        type: boolean\n        default: false$",
        )
        smoke, draft = self.windows_workflow.split("\n  upload-to-draft:\n", 1)
        self.assertNotIn("contents: write", smoke)
        self.assertNotIn("gh release upload", smoke)
        self.assertIn("Verify install, upgrade", smoke)
        self.assertIn("Verify portable move", smoke)
        self.assertIn("actions/upload-artifact@", smoke)
        self.assertIn("needs: release-smoke", draft)
        self.assertIn("if: inputs.upload_to_draft", draft)
        self.assertIn("contents: write", draft)
        # 草稿的 tag 可能尚未创建为 Git ref（tag_name 为 untagged-…），
        # 必须按 tag_name 或发布名称解析 Release ID 并确认 draft。
        self.assertIn("select(.draft == true)", draft)
        self.assertIn(
            r'select(.tag_name == \"$TAG\" or .name == \"MEFinder $TAG\")',
            draft,
        )
        # 上传前按名称删除同名附件，再按 Release ID 直传。
        self.assertIn("releases/$release_id/assets", draft)
        self.assertIn("gh api -X DELETE", draft)
        self.assertIn(
            "https://uploads.github.com/repos/$GITHUB_REPOSITORY/releases/$release_id/assets",
            draft,
        )
        self.assertNotIn('gh release upload "$TAG"', draft)

    def test_windows_release_gate_keeps_install_verification_bounded(self) -> None:
        # Installers launch the installed app. PowerShell -Wait follows that
        # child and deadlocks until the job timeout, so wait only on the
        # installer process itself.
        self.assertNotIn("-Wait -PassThru", self.windows_workflow)
        self.assertGreaterEqual(self.windows_workflow.count("WaitForExit(120000)"), 3)


if __name__ == "__main__":
    unittest.main()
