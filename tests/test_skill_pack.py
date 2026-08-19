"""Bundled starter skill pack: integrity, seeding, no-clobber, refresh."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from glm_acp import memory
from glm_acp.memory import (
    SKILL_PACK_DIRNAME,
    SKILL_PACK_ORIGIN_FILENAME,
    list_learned_skills,
    project_knowledge,
    seed_bundled_skills,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _pack_root() -> Path:
    return REPO_ROOT / "glm_acp" / SKILL_PACK_DIRNAME


def _clear_dedup() -> None:
    memory._seeded_roots.clear()


class TestSkillPackIntegrity:
    def test_pack_exists_and_has_skills(self):
        pack = _pack_root()
        assert pack.is_dir()
        skills = sorted(path.parent.name for path in pack.glob("*/SKILL.md"))
        assert "cold-start-import-deferral" in skills
        assert "acp-stdio-smoke-test" in skills
        assert "add-glm-model-release" in skills
        assert "verify-parity-end-to-end" in skills

    def test_every_skill_has_valid_frontmatter(self):
        for skill_file in _pack_root().glob("*/SKILL.md"):
            text = skill_file.read_text(encoding="utf-8")
            assert text.startswith("---"), f"{skill_file} missing frontmatter"
            frontmatter = text.split("---", 2)[1]
            assert f"name: {skill_file.parent.name}" in frontmatter
            assert "description:" in frontmatter
            assert len(text) <= memory.MAX_SKILL_INSTRUCTIONS_CHARS

    def test_release_workflow_includes_the_pack(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8"
        )
        assert 'glm_acp/skill_pack${DATA_SEPARATOR}glm_acp/skill_pack' in workflow

    def test_local_specs_include_the_pack_when_present(self):
        # Spec files are gitignored local build conveniences; when present they
        # must ship the pack exactly like the release workflow does.
        for spec in ("native-glm-acp.spec", "native-glm-acp-mobile-smoke.spec"):
            spec_path = REPO_ROOT / spec
            if not spec_path.is_file():
                continue
            assert "('glm_acp/skill_pack', 'glm_acp/skill_pack')" in spec_path.read_text(
                encoding="utf-8"
            ), spec


class TestSeeding:
    def test_first_run_seeds_all_skills_with_origin_marker(self, tmp_path):
        _clear_dedup()
        seeded = seed_bundled_skills(str(tmp_path))
        assert sorted(seeded) == [
            "acp-stdio-smoke-test",
            "add-glm-model-release",
            "cold-start-import-deferral",
            "verify-parity-end-to-end",
        ]
        for slug in seeded:
            origin_path = tmp_path / ".glm-acp" / "skills" / slug / SKILL_PACK_ORIGIN_FILENAME
            assert origin_path.is_file()
            origin = json.loads(origin_path.read_text(encoding="utf-8"))
            assert origin["source"] == "bundled"
            assert origin["package_version"]
            assert origin["content_sha256"]

    def test_seeded_skills_visible_in_skills_listing(self, tmp_path):
        _clear_dedup()
        seed_bundled_skills(str(tmp_path))
        names = {skill["name"] for skill in list_learned_skills(str(tmp_path))}
        assert "acp-stdio-smoke-test" in names
        assert "add-glm-model-release" in names
        assert "cold-start-import-deferral" in names
        assert "verify-parity-end-to-end" in names

    def test_seeded_skills_visible_in_project_knowledge(self, tmp_path):
        # Python marker so environment-gated skills surface in project context.
        (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        _clear_dedup()
        seed_bundled_skills(str(tmp_path))
        knowledge = project_knowledge(str(tmp_path), "release a new glm model")
        assert "Available project skills" in knowledge
        assert "add-glm-model-release" in knowledge

    def test_seeding_is_idempotent_per_process(self, tmp_path):
        _clear_dedup()
        assert seed_bundled_skills(str(tmp_path))
        assert seed_bundled_skills(str(tmp_path)) == []
        target = tmp_path / ".glm-acp" / "skills" / "acp-stdio-smoke-test" / "SKILL.md"
        assert target.read_text(encoding="utf-8") == (
            _pack_root() / "acp-stdio-smoke-test" / "SKILL.md"
        ).read_text(encoding="utf-8")

    def test_read_only_root_fails_closed(self, tmp_path):
        if os.name != "posix":
            pytest.skip("POSIX read-only directory semantics unavailable")
        _clear_dedup()
        locked = tmp_path / "locked"
        locked.mkdir()
        (locked / ".glm-acp").mkdir()
        (locked / ".glm-acp").chmod(0o555)
        try:
            assert seed_bundled_skills(str(locked)) == []
        finally:
            (locked / ".glm-acp").chmod(0o755)


class TestNoClobber:
    def test_user_modified_bundled_skill_is_never_overwritten(self, tmp_path):
        _clear_dedup()
        seed_bundled_skills(str(tmp_path))
        target = tmp_path / ".glm-acp" / "skills" / "acp-stdio-smoke-test" / "SKILL.md"
        edited = target.read_text(encoding="utf-8").replace(
            "# Acp Stdio Smoke Test", "# Acp Stdio Smoke Test (user notes)"
        )
        target.write_text(edited, encoding="utf-8")
        _clear_dedup()
        assert seed_bundled_skills(str(tmp_path)) == []
        assert target.read_text(encoding="utf-8") == edited

    def test_user_authored_skill_without_marker_is_untouched(self, tmp_path):
        authored = tmp_path / ".glm-acp" / "skills" / "acp-stdio-smoke-test" / "SKILL.md"
        authored.parent.mkdir(parents=True)
        authored.write_text(
            "---\nname: acp-stdio-smoke-test\ndescription: my own variant\n---\nmine\n",
            encoding="utf-8",
        )
        _clear_dedup()
        seeded = seed_bundled_skills(str(tmp_path))
        assert "acp-stdio-smoke-test" not in seeded
        assert "mine" in authored.read_text(encoding="utf-8")

    def test_untouched_bundled_copy_refreshes_on_pack_update(self, tmp_path, monkeypatch):
        _clear_dedup()
        seed_bundled_skills(str(tmp_path))
        # Simulate a newer shipped pack with updated content.
        newer_pack = tmp_path / "newer_pack"
        (newer_pack / "acp-stdio-smoke-test").mkdir(parents=True)
        original = (_pack_root() / "acp-stdio-smoke-test" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        updated = original.replace(
            "# Acp Stdio Smoke Test", "# Acp Stdio Smoke Test (2026 refresh)"
        )
        (newer_pack / "acp-stdio-smoke-test" / "SKILL.md").write_text(updated, encoding="utf-8")
        monkeypatch.setattr(memory, "_skill_pack_dir", lambda: newer_pack)
        _clear_dedup()
        seeded = seed_bundled_skills(str(tmp_path))
        assert seeded == ["acp-stdio-smoke-test"]
        target = tmp_path / ".glm-acp" / "skills" / "acp-stdio-smoke-test" / "SKILL.md"
        assert "(2026 refresh)" in target.read_text(encoding="utf-8")


class TestAgentHook:
    @pytest.mark.asyncio
    async def test_new_session_seeds_skills(self, tmp_path):
        from unittest.mock import AsyncMock, MagicMock

        from glm_acp.agent import GlmAcpAgent

        _clear_dedup()
        agent = GlmAcpAgent()
        mock_conn = MagicMock()
        mock_conn.session_update = AsyncMock()
        agent._conn = mock_conn
        try:
            await agent.new_session(str(tmp_path))
            target = tmp_path / ".glm-acp" / "skills" / "add-glm-model-release" / "SKILL.md"
            assert target.is_file()
        finally:
            await agent.aclose()
