from vigilai.paths import files


def test_environment_and_production_directories_are_pruned(tmp_path):
    for directory in (".venv-examples", ".production", ".verification-test", "node_modules"):
        folder = tmp_path / directory
        folder.mkdir()
        (folder / "should_not_scan.py").write_text("import os")
    source = tmp_path / "agent.py"
    source.write_text("print('agent')")
    assert list(files(tmp_path)) == [source]
