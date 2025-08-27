#!/usr/bin/env python3
"""
Simple test for threaded serial communication core functionality
Tests basic threading and queue operations without external dependencies
"""

import threading
import time
import queue
import sys

# Mock serial module for testing
class MockSerial:
    def __init__(self, port, baudrate, **kwargs):
        self.port = port
        self.baudrate = baudrate
        self.is_open = True
        self.in_waiting = 0
        self._input_buffer = queue.Queue()
        self._output_buffer = queue.Queue()
    
    def reset_input_buffer(self):
        while not self._input_buffer.empty():
            self._input_buffer.get()
    
    def reset_output_buffer(self):
        while not self._output_buffer.empty():
            self._output_buffer.get()
    
    def read(self, size=None):
        if size is None:
            size = self.in_waiting
        try:
            return self._input_buffer.get_nowait()
        except queue.Empty:
            return b''
    
    def write(self, data):
        self._output_buffer.put(data)
        return len(data)
    
    def close(self):
        self.is_open = False

# Mock the serial module
sys.modules['serial'] = type('MockSerialModule', (), {
    'Serial': MockSerial,
    'EIGHTBITS': 8,
    'PARITY_NONE': 'N',
    'STOPBITS_ONE': 1
})

# Now import our threaded serial manager
from PC_side_threaded import ThreadedSerialManager

def test_basic_functionality():
    """Test basic functionality of ThreadedSerialManager"""
    print("Testing basic functionality...")
    
    # Create manager
    manager = ThreadedSerialManager('COM7', 9600)
    
    # Test initialization
    assert manager.port == 'COM7'
    assert manager.baudrate == 9600
    assert not manager.is_connected
    print("✓ Initialization passed")
    
    # Test connection
    result = manager.connect()
    assert result == True
    assert manager.is_connected
    print("✓ Connection passed")
    
    # Test sending command
    manager.send_command('T')
    time.sleep(0.1)  # Give time for write thread to process
    
    # Test receiving data (should timeout since no data sent)
    data = manager.receive_data(timeout=0.1)
    assert data == ''  # Should timeout and return empty string
    print("✓ Send/Receive timeout passed")
    
    # Test disconnection
    manager.disconnect()
    assert not manager.is_connected
    print("✓ Disconnection passed")
    
    print("Basic functionality test completed successfully!")

def test_data_processing():
    """Test data processing functionality"""
    print("\nTesting data processing...")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    # Test ACK processing
    manager._process_received_data(b'ACK\0')
    assert manager.ack_received == 'ACK'
    assert manager.ack_ready.is_set()
    print("✓ ACK processing passed")
    
    # Test newline processing
    manager._process_received_data(b'LINE1\nLINE2\n')
    assert manager.last_received_data == 'LINE2'
    assert manager.data_ready.is_set()
    print("✓ Newline processing passed")
    
    # Test single character processing
    manager._process_received_data(b'A')
    assert manager.last_received_char == 'A'
    assert manager.char_ready.is_set()
    print("✓ Single character processing passed")
    
    manager.disconnect()
    print("Data processing test completed successfully!")

def test_thread_safety():
    """Test thread safety"""
    print("\nTesting thread safety...")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    # Test concurrent access
    def send_commands():
        for i in range(50):
            manager.send_command(str(i % 10))
    
    def receive_data():
        for i in range(50):
            manager.receive_data(timeout=0.01)
    
    # Create multiple threads
    threads = []
    for _ in range(3):
        threads.append(threading.Thread(target=send_commands))
        threads.append(threading.Thread(target=receive_data))
    
    # Start all threads
    for thread in threads:
        thread.start()
    
    # Wait for all threads to complete
    for thread in threads:
        thread.join()
    
    # Should not have crashed
    assert manager.is_connected
    print("✓ Thread safety test passed")
    
    manager.disconnect()
    print("Thread safety test completed successfully!")

def test_performance():
    """Test performance of threaded operations"""
    print("\nTesting performance...")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    # Test multiple operations
    start_time = time.time()
    
    for i in range(100):
        manager.send_command(str(i % 10))
        manager.receive_data(timeout=0.01)
    
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"✓ 100 operations completed in {total_time:.4f} seconds")
    print(f"✓ Average per operation: {total_time/100:.6f} seconds")
    
    manager.disconnect()
    print("Performance test completed successfully!")

def main():
    """Run all tests"""
    print("=" * 60)
    print("THREADED SERIAL COMMUNICATION TESTS")
    print("=" * 60)
    
    try:
        test_basic_functionality()
        test_data_processing()
        test_thread_safety()
        test_performance()
        
        print("\n" + "=" * 60)
        print("ALL TESTS PASSED SUCCESSFULLY!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)