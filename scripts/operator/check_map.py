"""Test the Operator image with an isolated synthetic OccupancyGrid and X11."""
import os
from pathlib import Path
import signal
import subprocess
import time

from nav_msgs.msg import OccupancyGrid
import rclpy
from rclpy.qos import DurabilityPolicy, QoSProfile


def main():
    if set(os.listdir('/sys/class/net')) != {'lo'} or not os.getenv('DISPLAY'):
        raise SystemExit('Use docker run --network none with a test display')
    rclpy.init()
    node = rclpy.create_node('operator_test_map')
    publisher = node.create_publisher(
        OccupancyGrid, '/map', QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    grid = OccupancyGrid()
    grid.header.frame_id = 'map'
    grid.info.width = 71
    grid.info.height = 85
    grid.info.resolution = 0.05
    grid.info.origin.orientation.w = 1.0
    grid.info.origin.position.x = -1.8
    grid.info.origin.position.y = -2.1
    grid.data = [
        -1 if y < 10 else 100 if 20 <= x < 40 else 0
        for y in range(grid.info.height) for x in range(grid.info.width)]
    log = Path('/tmp/operator-map.log')
    with log.open('w') as output:
        process = subprocess.Popen(
            ['ros2', 'launch', 'sanehal_operator', 'operator.launch.py'],
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic() + 20
            while process.poll() is None and time.monotonic() < deadline:
                grid.header.stamp = node.get_clock().now().to_msg()
                publisher.publish(grid)
                time.sleep(0.2)
                if 'Trying to create a map of size 71 x 85' in log.read_text():
                    time.sleep(3)
                    break
            else:
                raise SystemExit('RViz did not load the test map')
            if process.poll() is not None or '[ERROR]' in log.read_text():
                raise SystemExit('RViz exited or reported an error')
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            print(log.read_text())
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
