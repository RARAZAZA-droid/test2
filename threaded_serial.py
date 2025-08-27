import threading
import queue
import time
import serial as ser
from typing import Optional, Union, Callable


class ThreadedSerial:
    """
    A thread-safe serial communication class that provides non-blocking operations
    while maintaining the same interface as blocking serial operations.
    """
    
    def __init__(self, port: str, baudrate: int = 9600, timeout: float = 1.0):
        """
        Initialize the threaded serial connection.
        
        Args:
            port: Serial port (e.g., 'COM7')
            baudrate: Communication speed
            timeout: Timeout for operations
        """
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        
        # Serial connection
        self.serial_conn = None
        
        # Threading components
        self.read_thread = None
        self.write_thread = None
        self.running = False
        
        # Thread-safe queues
        self.write_queue = queue.Queue()
        self.read_buffer = queue.Queue()
        
        # Synchronization
        self.read_lock = threading.Lock()
        self.write_lock = threading.Lock()
        
        # For acknowledgment handling
        self.ack_queue = queue.Queue()
        
        # Data buffers for different types of reads
        self.line_buffer = ""
        self.char_buffer = queue.Queue()
        
        # Error handling
        self.error_callback = None
        self.last_error = None
        
    def connect(self):
        """Initialize and start the threaded serial connection."""
        try:
            self.serial_conn = ser.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=ser.EIGHTBITS,
                parity=ser.PARITY_NONE,
                stopbits=ser.STOPBITS_ONE,
                timeout=0.1  # Non-blocking reads in thread
            )
            
            # Clear buffers
            self.serial_conn.reset_input_buffer()
            self.serial_conn.reset_output_buffer()
            
            # Start threads
            self.running = True
            self.read_thread = threading.Thread(target=self._read_worker, daemon=True)
            self.write_thread = threading.Thread(target=self._write_worker, daemon=True)
            
            self.read_thread.start()
            self.write_thread.start()
            
            return True
            
        except Exception as e:
            self.last_error = str(e)
            if self.error_callback:
                self.error_callback(e)
            return False
    
    def disconnect(self):
        """Stop threads and close the serial connection."""
        self.running = False
        
        # Wait for threads to finish
        if self.read_thread and self.read_thread.is_alive():
            self.read_thread.join(timeout=2.0)
        if self.write_thread and self.write_thread.is_alive():
            self.write_thread.join(timeout=2.0)
        
        # Close serial connection
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.close()
    
    def _read_worker(self):
        """Background thread for reading from serial port."""
        while self.running and self.serial_conn and self.serial_conn.is_open:
            try:
                # Read available data
                if self.serial_conn.in_waiting > 0:
                    data = self.serial_conn.read(self.serial_conn.in_waiting)
                    if data:
                        self._process_incoming_data(data)
                else:
                    time.sleep(0.01)  # Small delay to prevent excessive CPU usage
                    
            except Exception as e:
                self.last_error = str(e)
                if self.error_callback:
                    self.error_callback(e)
                time.sleep(0.1)
    
    def _write_worker(self):
        """Background thread for writing to serial port."""
        while self.running:
            try:
                # Get data from write queue with timeout
                write_item = self.write_queue.get(timeout=0.1)
                if write_item is None:  # Shutdown signal
                    break
                
                data, delay = write_item
                
                # Write data
                if self.serial_conn and self.serial_conn.is_open:
                    with self.write_lock:
                        self.serial_conn.write(data)
                        self.serial_conn.flush()
                    
                    # Apply delay if specified
                    if delay > 0:
                        time.sleep(delay)
                        
                self.write_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                self.last_error = str(e)
                if self.error_callback:
                    self.error_callback(e)
    
    def _process_incoming_data(self, data: bytes):
        """Process incoming data and distribute to appropriate buffers."""
        try:
            decoded_data = data.decode('ascii', errors='ignore')
            
            for char in decoded_data:
                # Add to line buffer
                self.line_buffer += char
                
                # Add individual characters to char buffer
                self.char_buffer.put(char)
                
                # Check for line endings
                if char == '\n':
                    line = self.line_buffer.strip()
                    self.line_buffer = ""
                    self.read_buffer.put(line)
                
                # Check for ACK termination
                if char == '\0':
                    ack_data = self.line_buffer.replace('\0', '').strip()
                    self.line_buffer = ""
                    if ack_data:  # Only put non-empty ACK data
                        self.ack_queue.put(ack_data)
                        
        except Exception as e:
            self.last_error = str(e)
            if self.error_callback:
                self.error_callback(e)
    
    def write_command(self, char: str, delay: float = 0.05):
        """
        Write a single character command (non-blocking).
        
        Args:
            char: Character to send
            delay: Delay after sending
        """
        data = bytes(char, 'ascii')
        self.write_queue.put((data, delay))
    
    def write_data(self, data_str: str, terminator: str = '$', delay: float = 0.1):
        """
        Write data string with terminator (non-blocking).
        
        Args:
            data_str: String data to send
            terminator: Terminator character
            delay: Delay between characters
        """
        # Send each character with delay
        for char in data_str:
            self.write_command(char, 0.05)
        
        # Add delay and terminator
        time.sleep(delay)
        self.write_command(terminator, 0)
    
    def write_command_txt(self, value: int):
        """
        Write 16-bit value as two bytes (non-blocking).
        
        Args:
            value: Integer value to send as 2 bytes
        """
        data = value.to_bytes(2, byteorder='big')
        first_byte = bytes([data[0]])
        second_byte = bytes([data[1]])
        
        self.write_queue.put((first_byte, 0.05))
        self.write_queue.put((second_byte, 0.05))
    
    def read_line(self, timeout: Optional[float] = None) -> Optional[str]:
        """
        Read a line terminated by newline (blocking with timeout).
        
        Args:
            timeout: Maximum time to wait for data
            
        Returns:
            Line string or None if timeout
        """
        if timeout is None:
            timeout = self.timeout
            
        try:
            return self.read_buffer.get(timeout=timeout)
        except queue.Empty:
            return None
    
    def read_ack(self, timeout: Optional[float] = None) -> Optional[str]:
        """
        Read acknowledgment data (blocking with timeout).
        
        Args:
            timeout: Maximum time to wait for ACK
            
        Returns:
            ACK string or None if timeout
        """
        if timeout is None:
            timeout = self.timeout
            
        try:
            return self.ack_queue.get(timeout=timeout)
        except queue.Empty:
            return None
    
    def read_char(self, timeout: Optional[float] = None) -> Optional[str]:
        """
        Read a single character (blocking with timeout).
        
        Args:
            timeout: Maximum time to wait for character
            
        Returns:
            Character string or None if timeout
        """
        if timeout is None:
            timeout = self.timeout
            
        try:
            return self.char_buffer.get(timeout=timeout)
        except queue.Empty:
            return None
    
    def read_until_terminator(self, terminator: bytes = b'\n', timeout: Optional[float] = None) -> Optional[bytes]:
        """
        Read data until terminator is found (blocking with timeout).
        
        Args:
            terminator: Byte sequence to read until
            timeout: Maximum time to wait
            
        Returns:
            Data bytes or None if timeout
        """
        if timeout is None:
            timeout = self.timeout
            
        start_time = time.time()
        data = b''
        
        while time.time() - start_time < timeout:
            try:
                char = self.char_buffer.get(timeout=0.1)
                if char:
                    char_bytes = char.encode('ascii')
                    data += char_bytes
                    if data.endswith(terminator):
                        return data
            except queue.Empty:
                continue
                
        return None if not data else data
    
    def set_error_callback(self, callback: Callable):
        """Set callback function for error handling."""
        self.error_callback = callback
    
    def is_connected(self) -> bool:
        """Check if serial connection is active."""
        return (self.serial_conn is not None and 
                self.serial_conn.is_open and 
                self.running and
                self.read_thread.is_alive() and 
                self.write_thread.is_alive())
    
    def get_last_error(self) -> Optional[str]:
        """Get the last error that occurred."""
        return self.last_error
    
    def flush_buffers(self):
        """Clear all internal buffers."""
        # Clear queues
        while not self.read_buffer.empty():
            try:
                self.read_buffer.get_nowait()
            except queue.Empty:
                break
        
        while not self.ack_queue.empty():
            try:
                self.ack_queue.get_nowait()
            except queue.Empty:
                break
                
        while not self.char_buffer.empty():
            try:
                self.char_buffer.get_nowait()
            except queue.Empty:
                break
        
        # Clear line buffer
        self.line_buffer = ""