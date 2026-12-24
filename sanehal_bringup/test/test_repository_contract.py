import os
from pathlib import Path
import re
import shutil
import subprocess

import yaml


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_source_dependencies_are_pinned():
    repos = yaml.safe_load(
        (REPOSITORY_ROOT / 'build_depends.repos').read_text(encoding='utf-8')
    )['repositories']
    commit = re.compile(r'^[0-9a-f]{40}$')
    for name in (
        'PlayStation-JoyInterface-ROS2',
        'DynamixelSDK',
        'dynamixel_hardware_interface',
        'dynamixel_interfaces',
    ):
        assert commit.fullmatch(repos[name]['version']), name
    assert repos['HesaiLidar_ROS_2.0']['version'] == 'v2.0.12'


def test_setup_does_not_update_existing_source_repositories():
    setup = (REPOSITORY_ROOT / 'setup.bash').read_text(encoding='utf-8')
    assert '--skip-existing' in setup
    assert 'vcs pull' not in setup
    assert 'ROS_DISTRO:-' in setup
    assert '--rosdistro jazzy' in setup
    assert 'for command_name in vcs rosdep colcon; do' in setup


def test_wheel_cylinder_axial_inertia_stays_on_local_z():
    xacro = (
        REPOSITORY_ROOT / 'sanehal_vehicle_description/urdf/sanehal.xacro'
    ).read_text(encoding='utf-8')
    axial_izz = (
        'izz="${wheel_mass / 2.0 * wheel_radius*wheel_radius}"'
    )
    assert xacro.count(axial_izz) == 2


def test_removed_runtime_dependencies_do_not_return():
    package = (REPOSITORY_ROOT / 'sanehal/package.xml').read_text(encoding='utf-8')
    vehicle_package = (
        REPOSITORY_ROOT / 'sanehal_vehicle_description/package.xml'
    ).read_text(encoding='utf-8')
    dependency_manifest = (
        REPOSITORY_ROOT / 'build_depends.repos'
    ).read_text(encoding='utf-8')
    assert 'sanehal_vehicle_sandbox' not in package
    assert '<exec_depend>mock_components</exec_depend>' not in vehicle_package
    assert 'ldlidar' not in dependency_manifest.lower()
    assert 'ld19' not in dependency_manifest.lower()


def test_issue_29_runbook_keeps_safety_and_evidence_gates():
    runbook = (
        REPOSITORY_ROOT / 'docs/sanehal2_system_integration.md'
    ).read_text(encoding='utf-8')
    for required in (
        'Readiness gate',
        'Teleoperation safety sequence',
        'Mapping, recovery, and shutdown',
        'Acceptance cases',
        'Evidence record',
        'F01',
        'E01',
        'X01',
        'Issue #47',
    ):
        assert required in runbook


def test_setup_scopes_import_and_rosdep_to_selected_packages(tmp_path):
    # Exercise colcon discovery with a sibling checkout, without installing anything.
    root = tmp_path / 'src' / 'sanehal'
    root.mkdir(parents=True)
    for name in ('setup.bash', 'build_depends.repos'):
        shutil.copy(REPOSITORY_ROOT / name, root)
    for manifest in REPOSITORY_ROOT.glob('sanehal*/package.xml'):
        target = root / manifest.parent.name
        target.mkdir()
        shutil.copy(manifest, target)
    simulator = root.parent / 'sanehal_sim'
    simulator.mkdir()
    (simulator / 'package.xml').write_text(
        (root / 'sanehal' / 'package.xml').read_text().replace(
            '<name>sanehal</name>', '<name>sanehal_sim</name>'))
    for name, body in (
        ('vcs', 'cat > imported.yaml'),
        ('rosdep', 'echo "$@" >> rosdep.log'),
    ):
        command = tmp_path / name
        command.write_text('#!/bin/sh\n' + body + '\n')
        command.chmod(0o755)
    env = dict(os.environ, ROS_DISTRO='jazzy', PATH=f"{tmp_path}:{os.environ['PATH']}")
    for args in (['--robot'], []):
        (tmp_path / 'rosdep.log').write_text('')
        subprocess.run(['bash', root / 'setup.bash', *args], cwd=tmp_path, env=env, check=True)
        repos = yaml.safe_load((tmp_path / 'imported.yaml').read_text())['repositories']
        paths = (tmp_path / 'rosdep.log').read_text()
        assert 'HesaiLidar_ROS_2.0' in repos
        assert 'sanehal_vehicle_description' in paths
        assert 'sanehal_bringup' in paths
        assert 'sanehal_sim' not in paths
        assert ('sanehal_operator' in paths) == (not args)
        assert ('PlayStation-JoyInterface-ROS2' in repos) == (not args)
