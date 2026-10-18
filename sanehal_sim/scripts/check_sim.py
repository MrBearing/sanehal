#!/usr/bin/env python3
"""Check live simulator inputs and optionally exercise its drive interface."""
import argparse
import json
import math
import time

import numpy as np
import rclpy
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu, PointCloud2
from sensor_msgs_py import point_cloud2


def stamp(message):
    value = message.header.stamp
    return value.sec + value.nanosec * 1e-9


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drive', action='store_true',
                        help='Drive only after simulated inputs arrive')
    parser.add_argument('--require-lio', action='store_true')
    parser.add_argument('--timeout', type=float, default=120.0, help='Wall-clock timeout')
    args = parser.parse_args()
    rclpy.init()
    node = Node('check_sanehal_sim', parameter_overrides=[
        rclpy.parameter.Parameter('use_sim_time', value=True)])
    samples = {key: [] for key in ('cloud', 'imu', 'truth', 'wheel', 'lio')}
    latest = {}
    errors = []

    def callback(key):
        def receive(message):
            value = stamp(message)
            if samples[key] and value <= samples[key][-1]:
                errors.append(f'{key}: non-increasing timestamp')
            samples[key].append(value)
            latest[key] = message
        return receive

    subscriptions = []
    for key, topic, kind in (
        ('cloud', '/lidar_points', PointCloud2), ('imu', '/lidar_imu', Imu),
        ('truth', '/sim/ground_truth', Odometry),
        ('wheel', '/sanehal_base_controller/odom', Odometry),
        ('lio', '/Odometry', Odometry),
    ):
        subscriptions.append(node.create_subscription(
            kind, topic, callback(key), qos_profile_sensor_data))
    publisher = node.create_publisher(TwistStamped, '/sanehal_base_controller/cmd_vel', 10)
    deadline = time.monotonic() + args.timeout
    start = None
    start_position = None
    displacement = 0.0
    lio_start = None
    lio_displacement = None
    ready = False
    required = ['cloud', 'imu', 'truth', 'wheel'] + (['lio'] if args.require_lio else [])
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.02)
            if not all(samples[key] for key in required):
                continue
            if start is None:
                start = node.get_clock().now().nanoseconds * 1e-9
                start_position = latest['truth'].pose.pose.position
                if 'lio' in latest:
                    lio_start = latest['lio'].pose.pose.position
            elapsed = node.get_clock().now().nanoseconds * 1e-9 - start
            if args.drive:
                command = TwistStamped()
                command.header.stamp = node.get_clock().now().to_msg()
                # Still for 1 s, straight for 3 s, stopped for 1 s.
                command.twist.linear.x = 0.1 if 1.0 <= elapsed < 4.0 else 0.0
                publisher.publish(command)
            if elapsed >= 5.0:
                ready = True
                break
        if not ready:
            errors.append('Timed out waiting for five simulated seconds and required topics')
        if 'cloud' in latest:
            message = latest['cloud']
            points = point_cloud2.read_points(message)
            if not len(points) or not np.all(points['t'] == 0):
                errors.append('Cloud must be nonempty and instantaneous (all t=0)')
            if message.header.frame_id != 'hesai_lidar':
                errors.append('Wrong LiDAR frame')
        if 'imu' in latest:
            message = latest['imu']
            acceleration = message.linear_acceleration
            magnitude = math.sqrt(sum(v * v for v in (
                acceleration.x, acceleration.y, acceleration.z)))
            if message.header.frame_id != 'imu_link' or not 9.0 < magnitude < 10.5:
                errors.append('IMU frame or stationary gravity is invalid')
        if start_position is not None:
            position = latest['truth'].pose.pose.position
            displacement = math.hypot(position.x - start_position.x, position.y - start_position.y)
            if args.drive and not 0.15 < displacement < 0.5:
                errors.append(f'Unexpected drive displacement: {displacement:.3f} m')
        if lio_start is not None:
            position = latest['lio'].pose.pose.position
            lio_displacement = math.hypot(position.x - lio_start.x, position.y - lio_start.y)
            if args.drive and abs(lio_displacement - displacement) > 0.10:
                errors.append('LIO and ground-truth displacement differ by more than 0.10 m')
        rates = {}
        for key in required:
            values = samples[key]
            rate = (len(values) - 1) / (values[-1] - values[0]) if len(values) > 1 else 0.0
            rates[key] = round(rate, 2)
            expected = 200 if key == 'imu' else 10 if key in ('cloud', 'lio') else 50
            if not expected * 0.7 < rate < expected * 1.3:
                errors.append(f'{key}: unexpected simulation-time rate {rate:.2f} Hz')
        for key in ('truth', 'wheel', 'lio'):
            if key in latest:
                position = latest[key].pose.pose.position
                if not all(math.isfinite(v) for v in (position.x, position.y, position.z)):
                    errors.append(f'{key}: nonfinite position')
        print(json.dumps({'rates_hz': rates, 'displacement_m': displacement,
                          'lio_displacement_m': lio_displacement,
                          'errors': sorted(set(errors))}, indent=2))
    except KeyboardInterrupt:
        errors.append('Interrupted')
    finally:
        if args.drive and start is not None and rclpy.ok():
            command = TwistStamped()
            command.header.stamp = node.get_clock().now().to_msg()
            publisher.publish(command)
            rclpy.spin_once(node, timeout_sec=0.1)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    raise SystemExit(1 if errors else 0)


if __name__ == '__main__':
    main()
