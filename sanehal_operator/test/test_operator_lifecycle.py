"""Exercise the installed launch file with mock Joy and private test topics."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

from geometry_msgs.msg import TwistStamped
import pytest
import rclpy
from sensor_msgs.msg import Joy


@contextmanager
def operator(tmp_path, monkeypatch, display):
    monkeypatch.setenv('ROS_DOMAIN_ID', '103')
    monkeypatch.setenv('ROS_AUTOMATIC_DISCOVERY_RANGE', 'LOCALHOST')
    monkeypatch.delenv('ROS_STATIC_PEERS', raising=False)
    monkeypatch.setenv('DISPLAY', display)
    monkeypatch.setenv('QT_QPA_PLATFORM', 'xcb')
    monkeypatch.setenv('LIBGL_ALWAYS_SOFTWARE', '1')
    monkeypatch.setenv('RCUTILS_COLORIZED_OUTPUT', '0')
    ns = f'/bench_{os.getpid()}'
    config = tmp_path / 'bench.yaml'
    config.write_text(
        'operator:\n  joy:\n    ros__parameters:\n      device_name: no_such_bench_device\n'
        f'  gamepad_teleop:\n    ros__parameters:\n      joy_topic: {ns}/joy\n')
    log = tmp_path / 'launch.log'
    rclpy.init()
    node = rclpy.create_node('operator_test')
    commands = []
    node.create_subscription(
        TwistStamped, ns + '/vel',
        lambda m: commands.append((time.monotonic(), m.twist.linear.x, m.twist.angular.z)), 20)
    pub = node.create_publisher(Joy, ns + '/joy', 1)

    def send(duration, held=True, axis=1.0, valid=True):
        msg = Joy(axes=[0., axis] + [0.] * 6, buttons=[0] * 16)
        msg.buttons[4] = int(held)
        if not valid:
            msg.axes = []
        end = time.monotonic() + duration
        while time.monotonic() < end:
            msg.header.stamp = node.get_clock().now().to_msg()
            pub.publish(msg)
            rclpy.spin_once(node, timeout_sec=0.02)
            time.sleep(0.01)

    with log.open('w') as output:
        process = subprocess.Popen([
            'ros2', 'launch', 'sanehal_operator', 'operator.launch.py',
            'enable_teleop:=true', f'gamepad_config_file:={config}',
            f'cmd_vel_topic:={ns}/vel',
        ], stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            yield process, log, node, send, commands
            process.wait(timeout=12)
            print(log.read_text())
            for pid in re.findall(r'process started with pid \[(\d+)\]', log.read_text()):
                assert not Path('/proc', pid).exists(), f'Operator child {pid} survived'
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            node.destroy_node()
            rclpy.shutdown()


def test_missing_display_stops_launch(tmp_path, monkeypatch):
    with operator(tmp_path, monkeypatch, ':65530') as (proc, log, _, send, commands):
        send(1.5)
        proc.wait(timeout=12)
        assert 'could not connect to display' in log.read_text()
        assert not any(x or z for _, x, z in commands)


@pytest.fixture
def virtual_display():
    if not shutil.which('Xvfb'):
        pytest.skip('install xvfb for the RViz crash test')
    with subprocess.Popen([
        'Xvfb', '-displayfd', '1', '-screen', '0', '1024x768x24', '-nolisten', 'tcp',
    ], stdout=subprocess.PIPE) as server:
        try:
            yield ':' + str(int(server.stdout.readline()))
        finally:
            server.terminate()


def test_restart_and_rviz_crash(tmp_path, monkeypatch, virtual_display):
    with operator(tmp_path, monkeypatch, virtual_display) as (proc, log, node, send, commands):
        deadline = time.monotonic() + 15
        while not node.get_subscriptions_info_by_topic('/map'):
            assert proc.poll() is None and time.monotonic() < deadline, log.read_text()
            send(0.1)
        send(0.4)
        assert not any(x or z for _, x, z in commands)
        send(0.25, False, 0.)
        send(0.35)
        assert commands[-1][1] == pytest.approx(0.05)
        send(0.2, False, 0.)
        assert commands[-1][1:] == (0., 0.)
        send(0.25)
        assert commands[-1][1] > 0

        # No Joy at all. Measure with a steady clock while spinning the receiver.
        start = time.monotonic()
        while commands[-1][1] and time.monotonic() - start < 1:
            rclpy.spin_once(node, timeout_sec=0.02)
        assert commands[-1][1:] == (0., 0.)
        print('Joy timeout to zero (s)', commands[-1][0] - start)
        send(0.2)
        send(0.2, False, 1.)
        send(0.2)
        assert commands[-1][1:] == (0., 0.)
        send(0.2, False, 0.)
        send(0.25)
        assert commands[-1][1] > 0
        send(0.15, valid=False)
        send(0.2)
        assert commands[-1][1:] == (0., 0.)
        send(0.25, False, 0.)
        send(0.25)
        assert commands[-1][1] > 0

        match = re.search(r'\[rviz2-\d+\]: process started with pid \[(\d+)\]', log.read_text())
        pid = int(match.group(1))
        assert os.getpgid(pid) == proc.pid
        start = time.monotonic()
        os.kill(pid, signal.SIGKILL)
        send(1.0)
        assert commands[-1][1:] == (0., 0.)
        assert 0 <= commands[-1][0] - start < 1.0
        print('RViz exit to zero (s)', commands[-1][0] - start)
