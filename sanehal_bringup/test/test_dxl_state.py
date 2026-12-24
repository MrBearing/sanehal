"""Exercise the installed feedback node with synthetic inputs on private topics."""

import subprocess
import time
import unittest
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_path
from control_msgs.msg import DynamicJointState, InterfaceValue
from dynamixel_interfaces.msg import DynamixelState
from launch import LaunchDescription
from launch_ros.actions import Node
import launch_testing.actions
import pytest
import rclpy
from rclpy.duration import Duration

TOPIC = 'dynamixel_hardware_interface/dxl_state'


@pytest.mark.launch_test
def generate_test_description():
    node = Node(
        package='sanehal_bringup', executable='dxl_state',
        remappings=[(TOPIC, '/test/dxl'), (TOPIC + '_raw', '/test/raw'),
                    ('dynamic_joint_states', '/test/feedback')],
    )
    return LaunchDescription([node, launch_testing.actions.ReadyToTest()])


class TestDxlState(unittest.TestCase):

    def test_registers(self):
        path = get_package_share_path('sanehal_vehicle_description') / 'urdf/sanehal.urdf.xacro'
        control = ET.fromstring(subprocess.check_output(['xacro', str(path)])).find('ros2_control')
        topic = control.find("hardware/param[@name='dynamixel_state_pub_msg_name']")
        self.assertEqual(topic.text, TOPIC + '_raw')
        for name, motor_id in [('left_wheel_dxl', '2'), ('right_wheel_dxl', '1')]:
            gpio = control.find(f"gpio[@name='{name}']")
            self.assertEqual(gpio.find("param[@name='ID']").text, motor_id)
            self.assertIsNotNone(gpio.find("state_interface[@name='Torque Enable']"))
            self.assertIsNone(gpio.find("command_interface[@name='Torque Enable']"))

    def test_register_feedback(self):
        rclpy.init()
        self.addCleanup(rclpy.shutdown)
        node = rclpy.create_node('test_dxl_feedback')
        self.addCleanup(node.destroy_node)
        raw = node.create_publisher(DynamixelState, '/test/raw', 1)
        feedback = node.create_publisher(DynamicJointState, '/test/feedback', 1)
        messages = []
        node.create_subscription(DynamixelState, '/test/dxl', messages.append, 10)
        status = DynamixelState(id=[2, 1], torque_state=[False, False], dxl_hw_state=[0, 4])
        states = DynamicJointState(
            joint_names=['right_wheel_dxl', 'left_wheel_dxl'],
            interface_values=[
                InterfaceValue(interface_names=['Torque Enable'], values=[0.0]),
                InterfaceValue(interface_names=['Present Velocity', 'Torque Enable'],
                               values=[0.0, 1.0]),
            ])

        def send(duration, offset=0, age=0):
            messages.clear()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                stamp = node.get_clock().now() - Duration(seconds=age)
                status.header.stamp = stamp.to_msg()
                states.header.stamp = (stamp - Duration(seconds=offset)).to_msg()
                raw.publish(status)
                feedback.publish(states)
                rclpy.spin_once(node, timeout_sec=0.02)
                if messages:
                    break
                time.sleep(0.01)

        send(10, offset=0.001)
        self.assertTrue(messages)
        self.assertEqual(list(messages[0].torque_state), [True, False])
        self.assertEqual(list(messages[0].dxl_hw_state), [0, 4])
        self.assertEqual(list(messages[0].id), [2, 1])

        # A missing, stale or invalid reading must never become a spurious OFF.
        send(0.3, age=1)
        self.assertFalse(messages)
        send(0.3, offset=0.010)
        self.assertFalse(messages)
        states.interface_values[0].values[0] = float('nan')
        send(0.3)
        self.assertFalse(messages)
        states.interface_values[0].values[0] = 1.0
        states.interface_values[1].values[1] = 0.0
        status.id = [1, 2]
        send(1)
        self.assertTrue(messages)
        self.assertEqual(list(messages[0].torque_state), [True, False])
