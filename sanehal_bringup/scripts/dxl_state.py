#!/usr/bin/env python3
"""Publish per-wheel torque feedback from the driver's synchronous register read."""

from control_msgs.msg import DynamicJointState
from dynamixel_interfaces.msg import DynamixelState
from message_filters import ApproximateTimeSynchronizer, Subscriber
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.time import Time

WHEELS = {2: 'left_wheel_dxl', 1: 'right_wheel_dxl'}
TOPIC = 'dynamixel_hardware_interface/dxl_state'


def torque_values(ids, states):
    """Match by motor ID and GPIO name. Never interpret missing feedback as OFF."""
    if len(ids) != len(WHEELS) or set(ids) != WHEELS.keys():
        raise ValueError('unexpected motor IDs')
    if len(states.joint_names) != len(states.interface_values):
        raise ValueError('mismatched GPIO names and data')
    values = []
    for motor_id in ids:
        name = WHEELS[motor_id]
        if states.joint_names.count(name) != 1:
            raise ValueError(f'missing or duplicate GPIO {name}')
        group = states.interface_values[states.joint_names.index(name)]
        if len(group.interface_names) != len(group.values):
            raise ValueError(f'mismatched interfaces and values for {name}')
        if group.interface_names.count('Torque Enable') != 1:
            raise ValueError(f'missing or duplicate Torque Enable for {name}')
        value = group.values[group.interface_names.index('Torque Enable')]
        if value not in (0.0, 1.0):
            raise ValueError(f'invalid Torque Enable for {name}')
        values.append(bool(value))
    return values


class DxlState(Node):
    """Keep the driver's header and fault fields, replacing only torque_state."""

    def __init__(self):
        super().__init__('sanehal_dxl_state')
        self.last_stamp = 0
        self.publisher = self.create_publisher(DynamixelState, TOPIC, 1)
        raw = Subscriber(self, DynamixelState, TOPIC + '_raw')
        states = Subscriber(self, DynamicJointState, 'dynamic_joint_states')
        # The driver stamps read() and the broadcaster stamps update() separately.
        # Match within half of one 100 Hz control period.
        self.sync = ApproximateTimeSynchronizer([raw, states], queue_size=5, slop=0.005)
        self.sync.registerCallback(self.publish_pair)

    def publish_pair(self, raw, states):
        now = self.get_clock().now().nanoseconds
        stamp = Time.from_msg(raw.header.stamp).nanoseconds
        feedback = Time.from_msg(states.header.stamp).nanoseconds
        if stamp <= self.last_stamp or not all(
                0 <= now - t < 50_000_000 for t in (stamp, feedback)):
            return
        try:
            raw.torque_state = torque_values(raw.id, states)
        except ValueError as error:
            self.get_logger().error(f'Invalid torque feedback: {error}', throttle_duration_sec=5)
            return
        self.publisher.publish(raw)
        self.last_stamp = stamp


def main():
    rclpy.init()
    node = DxlState()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
