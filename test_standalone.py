#!/usr/bin/env python3
"""
Simple test for standalone ThreadedSerialManager
"""

import time
import threading
from threaded_serial_manager import ThreadedSerialManager

def test_basic_operations():
    """Test basic operations"""
    print("Testing basic operations...")
    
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
    time.sleep(0.1)
    print("✓ Send command passed")
    
    # Test receiving data (should timeout)
    data = manager.receive_data(timeout=0.1)
    assert data == ''
    print("✓ Receive timeout passed")
    
    # Test disconnection
    manager.disconnect()
    assert not manager.is_connected
    print("✓ Disconnection passed")
    
    print("Basic operations test completed!")

def test_data_processing():
    """Test data processing"""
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
    print("Data processing test completed!")

def test_thread_safety():
    """Test thread safety"""
    print("\nTesting thread safety...")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    # Test concurrent access
    def send_commands():
        for i in range(20):
            manager.send_command(str(i % 10))
    
    def receive_data():
        for i in range(20):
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
    print("Thread safety test completed!")

def test_performance():
    """Test performance"""
    print("\nTesting performance...")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    # Test multiple operations
    start_time = time.time()
    
    for i in range(50):
        manager.send_command(str(i % 10))
        manager.receive_data(timeout=0.01)
    
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"✓ 50 operations completed in {total_time:.4f} seconds")
    print(f"✓ Average per operation: {total_time/50:.6f} seconds")
    
    manager.disconnect()
    print("Performance test completed!")

def main():
    """Run all tests"""
    print("=" * 50)
    print("THREADED SERIAL MANAGER TESTS")
    print("=" * 50)
    
    try:
        test_basic_operations()
        test_data_processing()
        test_thread_safety()
        test_performance()
        
        print("\n" + "=" * 50)
        print("ALL TESTS PASSED SUCCESSFULLY!")
        print("=" * 50)
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

if __name__ == '__main__':
    success = main()
    exit(0 if success else 1)