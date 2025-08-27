#!/usr/bin/env python3
"""
Standalone ThreadedSerialManager class for testing
This version doesn't depend on external modules and can be tested independently
"""

import threading
import time
import queue
from typing import Optional

class ThreadedSerialManager:
    """Manages serial communication in a threaded, non-blocking manner"""
    
    def __init__(self, port='COM7', baudrate=9600):
        self.port = port
        self.baudrate = baudrate
        self.serial_connection = None
        self.is_connected = False
        self.read_thread: Optional[threading.Thread] = None
        self.write_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()
        
        # Queues for communication
        self.read_queue = queue.Queue()
        self.write_queue = queue.Queue()
        self.ack_queue = queue.Queue()
        
        # Thread locks
        self.serial_lock = threading.Lock()
        self.data_lock = threading.Lock()
        
        # Data storage
        self.last_received_data = ''
        self.last_received_char = ''
        self.last_received_calib = b''
        self.ack_received = '0'
        
        # Event flags
        self.data_ready = threading.Event()
        self.char_ready = threading.Event()
        self.calib_ready = threading.Event()
        self.ack_ready = threading.Event()
    
    def connect(self) -> bool:
        """Initialize serial connection and start threads"""
        try:
            with self.serial_lock:
                # For testing, we'll just create a mock connection
                self.serial_connection = MockSerialConnection(self.port, self.baudrate)
                self.is_connected = True
            
            # Start communication threads
            self.read_thread = threading.Thread(target=self._read_worker, daemon=True)
            self.write_thread = threading.Thread(target=self._write_worker, daemon=True)
            
            self.read_thread.start()
            self.write_thread.start()
            
            return True
            
        except Exception as e:
            print(f"Failed to connect to {self.port}: {e}")
            return False
    
    def disconnect(self):
        """Close serial connection and stop threads"""
        self.stop_event.set()
        
        if self.read_thread and self.read_thread.is_alive():
            self.read_thread.join(timeout=1.0)
        
        if self.write_thread and self.write_thread.is_alive():
            self.write_thread.join(timeout=1.0)
        
        with self.serial_lock:
            if self.serial_connection:
                self.serial_connection.close()
        
        self.is_connected = False
    
    def _read_worker(self):
        """Background thread for reading serial data"""
        while not self.stop_event.is_set():
            try:
                if not self.is_connected:
                    time.sleep(0.1)
                    continue
                
                with self.serial_lock:
                    if self.serial_connection and hasattr(self.serial_connection, 'in_waiting'):
                        if self.serial_connection.in_waiting > 0:
                            # Read available data
                            data = self.serial_connection.read(self.serial_connection.in_waiting)
                            if data:
                                # Process different types of data
                                self._process_received_data(data)
                
                time.sleep(0.01)  # Small delay to prevent busy waiting
                
            except Exception as e:
                print(f"Error in read worker: {e}")
                time.sleep(0.1)
    
    def _write_worker(self):
        """Background thread for writing serial data"""
        while not self.stop_event.is_set():
            try:
                if not self.is_connected:
                    time.sleep(0.1)
                    continue
                
                # Process write queue
                try:
                    data = self.write_queue.get_nowait()
                    with self.serial_lock:
                        if self.serial_connection:
                            self.serial_connection.write(data)
                            time.sleep(0.05)  # Maintain original timing
                except queue.Empty:
                    time.sleep(0.01)
                
            except Exception as e:
                print(f"Error in write worker: {e}")
                time.sleep(0.1)
    
    def _process_received_data(self, data: bytes):
        """Process received serial data and categorize it"""
        try:
            # Try to decode as string
            decoded_data = data.decode('ascii', errors='ignore')
            
            # Check for different data patterns
            if b'\0' in data:  # ACK data
                ack_data = data.split(b'\0')[0].decode('ascii', errors='ignore')
                with self.data_lock:
                    self.ack_received = ack_data
                    self.ack_ready.set()
            
            elif b'\n' in data:  # Regular data with newline
                lines = decoded_data.split('\n')
                for line in lines:
                    if line.strip():
                        with self.data_lock:
                            self.last_received_data = line.strip()
                            self.data_ready.set()
            
            else:  # Single character or calibration data
                if len(data) == 1:  # Single character
                    with self.data_lock:
                        self.last_received_char = decoded_data
                        self.char_ready.set()
                else:  # Calibration data
                    with self.data_lock:
                        self.last_received_calib = data
                        self.calib_ready.set()
                        
        except Exception as e:
            print(f"Error processing received data: {e}")
    
    def send_command(self, char: str):
        """Send a command character"""
        if self.is_connected:
            self.write_queue.put(bytes(char, 'ascii'))
    
    def send_data(self, data_str: str):
        """Send data string"""
        if self.is_connected:
            for char in data_str:
                self.write_queue.put(bytes(char, 'ascii'))
                time.sleep(0.05)  # Maintain original timing
            
            time.sleep(0.1)
            self.write_queue.put(bytes('$', 'ascii'))
    
    def send_command_txt(self, char: int):
        """Send command text with length encoding"""
        if self.is_connected:
            data = char.to_bytes(2, byteorder='big')
            self.write_queue.put(bytes([data[0]]))
            time.sleep(0.05)
            self.write_queue.put(bytes([data[1]]))
            time.sleep(0.05)
    
    def receive_data(self, timeout: float = 1.0) -> str:
        """Receive data with timeout (non-blocking)"""
        if not self.is_connected:
            return ''
        
        # Wait for data to be ready
        if self.data_ready.wait(timeout):
            with self.data_lock:
                self.data_ready.clear()
                return self.last_received_data
        else:
            return ''  # Timeout
    
    def receive_char(self, timeout: float = 1.0) -> str:
        """Receive character with timeout (non-blocking)"""
        if not self.is_connected:
            return ''
        
        # Wait for character to be ready
        if self.char_ready.wait(timeout):
            with self.data_lock:
                self.char_ready.clear()
                return self.last_received_char
        else:
            return ''  # Timeout
    
    def receive_calib(self, timeout: float = 1.0) -> bytes:
        """Receive calibration data with timeout (non-blocking)"""
        if not self.is_connected:
            return b''
        
        # Wait for calibration data to be ready
        if self.calib_ready.wait(timeout):
            with self.data_lock:
                self.calib_ready.clear()
                return self.last_received_calib
        else:
            return b''  # Timeout
    
    def receive_ack(self, timeout: float = 1.0) -> str:
        """Receive ACK with timeout (non-blocking)"""
        if not self.is_connected:
            return '0'
        
        # Wait for ACK to be ready
        if self.ack_ready.wait(timeout):
            with self.data_lock:
                self.ack_ready.clear()
                return self.ack_received
        else:
            return '0'  # Timeout

class MockSerialConnection:
    """Mock serial connection for testing"""
    
    def __init__(self, port, baudrate):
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
    
    def add_test_data(self, data: bytes):
        """Add test data to the input buffer"""
        self._input_buffer.put(data)
        self.in_waiting = len(data)