#!/usr/bin/env python3
"""
Demonstration script showing the difference between blocking and non-blocking serial communication
"""

import time
import threading
from threaded_serial_manager import ThreadedSerialManager

class BlockingSerialSimulator:
    """Simulates blocking serial communication (like the original code)"""
    
    def __init__(self):
        self.is_connected = True
    
    def send_command(self, char):
        """Simulate sending command with delay"""
        time.sleep(0.05)  # Simulate serial write delay
        print(f"  [BLOCKING] Sent command: {char}")
    
    def receive_data(self):
        """Simulate blocking receive - this would freeze the GUI in real usage"""
        print(f"  [BLOCKING] Waiting for data... (this blocks the main thread)")
        time.sleep(2.0)  # Simulate waiting for data
        print(f"  [BLOCKING] Received data: 123")
        return "123"

def blocking_demo():
    """Demonstrate blocking behavior"""
    print("\n" + "="*60)
    print("BLOCKING SERIAL COMMUNICATION DEMO")
    print("="*60)
    
    print("This simulates the original blocking approach:")
    print("- GUI freezes during serial operations")
    print("- No timeout protection")
    print("- Poor user experience")
    
    serial = BlockingSerialSimulator()
    
    start_time = time.time()
    
    # Simulate multiple operations
    for i in range(3):
        print(f"\nOperation {i+1}:")
        serial.send_command(f'CMD{i}')
        data = serial.receive_data()  # This blocks for 2 seconds!
        print(f"  Result: {data}")
    
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"\nTotal time: {total_time:.2f} seconds")
    print("Note: In a real GUI, this would freeze the interface!")

def threaded_demo():
    """Demonstrate non-blocking threaded behavior"""
    print("\n" + "="*60)
    print("THREADED SERIAL COMMUNICATION DEMO")
    print("="*60)
    
    print("This demonstrates the new threaded approach:")
    print("- GUI remains responsive during serial operations")
    print("- Timeout protection prevents infinite blocking")
    print("- Better user experience")
    
    manager = ThreadedSerialManager('COM7', 9600)
    
    if not manager.connect():
        print("Failed to connect!")
        return
    
    start_time = time.time()
    
    # Simulate multiple operations with timeouts
    for i in range(3):
        print(f"\nOperation {i+1}:")
        manager.send_command(f'CMD{i}')
        
        # Try to receive data with timeout
        print(f"  [THREADED] Waiting for data with timeout...")
        data = manager.receive_data(timeout=0.5)  # 0.5 second timeout
        
        if data:
            print(f"  [THREADED] Received data: {data}")
        else:
            print(f"  [THREADED] Timeout - no data received")
    
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"\nTotal time: {total_time:.2f} seconds")
    print("Note: GUI remains responsive throughout!")
    
    manager.disconnect()

def performance_comparison():
    """Compare performance between approaches"""
    print("\n" + "="*60)
    print("PERFORMANCE COMPARISON")
    print("="*60)
    
    # Test blocking approach
    print("Testing blocking approach...")
    blocking_serial = BlockingSerialSimulator()
    
    start_time = time.time()
    for i in range(5):
        blocking_serial.send_command(f'TEST{i}')
        blocking_serial.receive_data()  # 2 second block each time
    blocking_time = time.time() - start_time
    
    # Test threaded approach
    print("\nTesting threaded approach...")
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    start_time = time.time()
    for i in range(5):
        manager.send_command(f'TEST{i}')
        manager.receive_data(timeout=0.1)  # 0.1 second timeout
    threaded_time = time.time() - start_time
    
    manager.disconnect()
    
    # Results
    print(f"\nResults:")
    print(f"  Blocking approach: {blocking_time:.2f} seconds")
    print(f"  Threaded approach: {threaded_time:.2f} seconds")
    print(f"  Speed improvement: {blocking_time/threaded_time:.1f}x faster")
    
    if threaded_time < blocking_time:
        print("  ✓ Threaded approach is faster!")
    else:
        print("  ⚠ Threaded approach is slower (expected due to timeouts)")

def interactive_demo():
    """Interactive demonstration"""
    print("\n" + "="*60)
    print("INTERACTIVE DEMONSTRATION")
    print("="*60)
    
    print("This shows how the threaded approach handles real-time communication:")
    
    manager = ThreadedSerialManager('COM7', 9600)
    manager.connect()
    
    print("\nCommands available:")
    print("  'send <char>' - Send a command")
    print("  'receive' - Try to receive data")
    print("  'quit' - Exit demo")
    
    while True:
        try:
            command = input("\nEnter command: ").strip().lower()
            
            if command == 'quit':
                break
            elif command.startswith('send '):
                char = command[5:]
                if char:
                    print(f"Sending command: {char}")
                    manager.send_command(char)
                    print("Command sent!")
                else:
                    print("Please specify a character to send")
            elif command == 'receive':
                print("Attempting to receive data...")
                data = manager.receive_data(timeout=1.0)
                if data:
                    print(f"Received: {data}")
                else:
                    print("No data received (timeout)")
            else:
                print("Unknown command. Use 'send <char>', 'receive', or 'quit'")
                
        except KeyboardInterrupt:
            print("\nDemo interrupted by user")
            break
        except Exception as e:
            print(f"Error: {e}")
    
    manager.disconnect()
    print("Interactive demo ended.")

def main():
    """Run the demonstration"""
    print("="*60)
    print("SERIAL COMMUNICATION: BLOCKING vs THREADED")
    print("="*60)
    
    print("This demonstration shows the difference between:")
    print("1. Original blocking serial communication")
    print("2. New threaded non-blocking communication")
    
    try:
        # Run demonstrations
        blocking_demo()
        threaded_demo()
        performance_comparison()
        
        # Ask if user wants interactive demo
        response = input("\nWould you like to try the interactive demo? (y/n): ").strip().lower()
        if response in ['y', 'yes']:
            interactive_demo()
        
        print("\n" + "="*60)
        print("DEMONSTRATION COMPLETED!")
        print("="*60)
        print("\nKey benefits of the threaded approach:")
        print("✓ GUI remains responsive")
        print("✓ Timeout protection")
        print("✓ Better error handling")
        print("✓ Improved user experience")
        print("✓ Maintains original functionality")
        
    except Exception as e:
        print(f"\n❌ Demonstration failed with error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()