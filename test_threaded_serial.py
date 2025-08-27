#!/usr/bin/env python3
"""
Test suite for threaded serial communication
Tests the ThreadedSerialManager class and its functionality
"""

import unittest
import time
import threading
import queue
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# Add the current directory to the path to import the threaded serial module
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import the threaded serial manager
from PC_side_threaded import ThreadedSerialManager

class TestThreadedSerialManager(unittest.TestCase):
    """Test cases for ThreadedSerialManager class"""
    
    def setUp(self):
        """Set up test fixtures before each test method"""
        self.serial_manager = ThreadedSerialManager('COM7', 9600)
    
    def tearDown(self):
        """Clean up after each test method"""
        if self.serial_manager.is_connected:
            self.serial_manager.disconnect()
    
    def test_initialization(self):
        """Test proper initialization of ThreadedSerialManager"""
        self.assertEqual(self.serial_manager.port, 'COM7')
        self.assertEqual(self.serial_manager.baudrate, 9600)
        self.assertFalse(self.serial_manager.is_connected)
        self.assertIsNone(self.serial_manager.serial_connection)
        self.assertIsNone(self.serial_manager.read_thread)
        self.assertIsNone(self.serial_manager.write_thread)
    
    def test_connect_success(self):
        """Test successful serial connection"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            
            result = self.serial_manager.connect()
            
            self.assertTrue(result)
            self.assertTrue(self.serial_manager.is_connected)
            self.assertIsNotNone(self.serial_manager.serial_connection)
            self.assertIsNotNone(self.serial_manager.read_thread)
            self.assertIsNotNone(self.serial_manager.write_thread)
            self.assertTrue(self.serial_manager.read_thread.is_alive())
            self.assertTrue(self.serial_manager.write_thread.is_alive())
    
    def test_connect_failure(self):
        """Test failed serial connection"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.side_effect = Exception("Connection failed")
            
            result = self.serial_manager.connect()
            
            self.assertFalse(result)
            self.assertFalse(self.serial_manager.is_connected)
    
    def test_disconnect(self):
        """Test proper disconnection"""
        # First connect
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Then disconnect
        self.serial_manager.disconnect()
        
        self.assertFalse(self.serial_manager.is_connected)
        self.assertFalse(self.serial_manager.read_thread.is_alive())
        self.assertFalse(self.serial_manager.write_thread.is_alive())
    
    def test_send_command(self):
        """Test sending commands through the write queue"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Send a command
        self.serial_manager.send_command('A')
        
        # Check if command was added to write queue
        self.assertEqual(self.serial_manager.write_queue.qsize(), 1)
        queued_data = self.serial_manager.write_queue.get_nowait()
        self.assertEqual(queued_data, b'A')
    
    def test_send_data(self):
        """Test sending data strings through the write queue"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Send data
        self.serial_manager.send_data('TEST')
        
        # Check if data was added to write queue (including the '$' terminator)
        expected_queue_size = 5  # 4 characters + 1 terminator
        self.assertEqual(self.serial_manager.write_queue.qsize(), expected_queue_size)
    
    def test_receive_data_timeout(self):
        """Test receiving data with timeout when no data is available"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Try to receive data with short timeout
        start_time = time.time()
        result = self.serial_manager.receive_data(timeout=0.1)
        end_time = time.time()
        
        # Should timeout and return empty string
        self.assertEqual(result, '')
        # Should timeout within reasonable time
        self.assertLess(end_time - start_time, 0.2)
    
    def test_receive_data_success(self):
        """Test successful data reception"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Simulate receiving data
        self.serial_manager.last_received_data = 'TEST_DATA'
        self.serial_manager.data_ready.set()
        
        # Receive the data
        result = self.serial_manager.receive_data()
        
        self.assertEqual(result, 'TEST_DATA')
        self.assertFalse(self.serial_manager.data_ready.is_set())
    
    def test_process_received_data_ack(self):
        """Test processing ACK data"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Simulate ACK data
        ack_data = b'ACK\0'
        self.serial_manager._process_received_data(ack_data)
        
        self.assertEqual(self.serial_manager.ack_received, 'ACK')
        self.assertTrue(self.serial_manager.ack_ready.is_set())
    
    def test_process_received_data_newline(self):
        """Test processing data with newlines"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Simulate data with newlines
        data_with_newlines = b'LINE1\nLINE2\n'
        self.serial_manager._process_received_data(data_with_newlines)
        
        self.assertEqual(self.serial_manager.last_received_data, 'LINE2')
        self.assertTrue(self.serial_manager.data_ready.is_set())
    
    def test_process_received_data_single_char(self):
        """Test processing single character data"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Simulate single character
        single_char = b'A'
        self.serial_manager._process_received_data(single_char)
        
        self.assertEqual(self.serial_manager.last_received_char, 'A')
        self.assertTrue(self.serial_manager.char_ready.is_set())
    
    def test_thread_safety(self):
        """Test thread safety of the serial manager"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Test concurrent access from multiple threads
        def send_commands():
            for i in range(100):
                self.serial_manager.send_command(str(i % 10))
        
        def receive_data():
            for i in range(100):
                self.serial_manager.receive_data(timeout=0.01)
        
        # Create multiple threads
        threads = []
        for _ in range(5):
            threads.append(threading.Thread(target=send_commands))
            threads.append(threading.Thread(target=receive_data))
        
        # Start all threads
        for thread in threads:
            thread.start()
        
        # Wait for all threads to complete
        for thread in threads:
            thread.join()
        
        # Should not have crashed or corrupted data
        self.assertTrue(self.serial_manager.is_connected)
    
    def test_error_handling(self):
        """Test error handling in worker threads"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            mock_serial.return_value.read.side_effect = Exception("Read error")
            self.serial_manager.connect()
        
        # Give some time for error to occur
        time.sleep(0.1)
        
        # Should still be connected despite errors
        self.assertTrue(self.serial_manager.is_connected)
    
    def test_cleanup_on_exit(self):
        """Test proper cleanup when the manager is destroyed"""
        with patch('serial.Serial') as mock_serial:
            mock_serial.return_value.is_open = True
            mock_serial.return_value.in_waiting = 0
            self.serial_manager.connect()
        
        # Verify threads are running
        self.assertTrue(self.serial_manager.read_thread.is_alive())
        self.assertTrue(self.serial_manager.write_thread.is_alive())
        
        # Cleanup
        self.serial_manager.disconnect()
        
        # Verify threads are stopped
        self.assertFalse(self.serial_manager.read_thread.is_alive())
        self.assertFalse(self.serial_manager.write_thread.is_alive())

class TestSerialCommunicationIntegration(unittest.TestCase):
    """Integration tests for serial communication functions"""
    
    def setUp(self):
        """Set up test fixtures"""
        # Mock the serial manager for integration tests
        self.mock_manager = Mock()
        self.mock_manager.is_connected = True
        self.mock_manager.send_command.return_value = None
        self.mock_manager.send_data.return_value = None
        self.mock_manager.receive_data.return_value = '123'
        self.mock_manager.receive_char.return_value = 'A'
        self.mock_manager.receive_ack.return_value = '1'
    
    @patch('PC_side_threaded.serial_manager')
    def test_send_command_integration(self, mock_serial_manager):
        """Test send_command function integration"""
        mock_serial_manager.__getitem__.return_value = self.mock_manager
        
        from PC_side_threaded import send_command
        send_command('T')
        
        self.mock_manager.send_command.assert_called_once_with('T')
    
    @patch('PC_side_threaded.serial_manager')
    def test_receive_data_integration(self, mock_serial_manager):
        """Test receive_data function integration"""
        mock_serial_manager.__getitem__.return_value = self.mock_manager
        
        from PC_side_threaded import receive_data
        result = receive_data()
        
        self.assertEqual(result, '123')
        self.mock_manager.receive_data.assert_called_once()

def run_performance_test():
    """Run performance comparison between blocking and non-blocking approaches"""
    print("\n" + "="*60)
    print("PERFORMANCE TEST RESULTS")
    print("="*60)
    
    # Test threaded approach
    print("\nTesting Threaded Serial Manager Performance:")
    
    with patch('serial.Serial') as mock_serial:
        mock_serial.return_value.is_open = True
        mock_serial.return_value.in_waiting = 0
        
        manager = ThreadedSerialManager('COM7', 9600)
        start_time = time.time()
        
        if manager.connect():
            # Test multiple operations
            for i in range(100):
                manager.send_command(str(i % 10))
                manager.receive_data(timeout=0.01)
            
            end_time = time.time()
            threaded_time = end_time - start_time
            
            print(f"Threaded approach: {threaded_time:.4f} seconds for 100 operations")
            print(f"Average per operation: {threaded_time/100:.6f} seconds")
            
            manager.disconnect()
        else:
            print("Failed to connect for performance test")
    
    print("\nPerformance test completed!")
    print("Note: This is a simulated test. Real performance depends on hardware and actual serial communication.")

if __name__ == '__main__':
    print("Starting Threaded Serial Communication Tests...")
    print("="*60)
    
    # Run unit tests
    print("\nRunning Unit Tests...")
    unittest.main(verbosity=2, exit=False)
    
    # Run performance test
    run_performance_test()
    
    print("\n" + "="*60)
    print("All tests completed!")
    print("="*60)