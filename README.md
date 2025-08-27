# BlockDT

## Prerequisites

### Install Python

1. **Linux/Ubuntu:**
   ```bash
   sudo apt update
   sudo apt install python3 python3-pip python3-venv
   ```

2. **macOS:**
   ```bash
   # Using Homebrew
   brew install python3
   
   # Or download from https://www.python.org/downloads/
   ```

3. **Windows:**
   - Download Python from https://www.python.org/downloads/
   - Make sure to check "Add Python to PATH" during installation

### Install Truffle

1. **Install Node.js** (required for Truffle):
   ```bash
   # Linux/Ubuntu
   sudo apt install nodejs npm
   
   # macOS
   brew install node
   
   # Windows - download from https://nodejs.org/
   ```

2. **Install Truffle globally:**
   ```bash
   npm install -g truffle
   ```

## Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Block-DT/BlockDT
   cd BlockDT
   ```

2. **Create and activate Python virtual environment:**
   ```bash
   python3 -m venv venv
   
   # Linux/macOS
   source venv/bin/activate
   
   # Windows
   venv\Scripts\activate
   ```

3. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### 1. Compile Smart Contracts

```bash
cd ethereum/
truffle compile
cd ..
```

### 2. Start the Blockchain

Navigate to the frontend directory and start Ganache:

```bash
cd frontend/
python start_ganache.py
```

### 3. Run the Application

Open a new terminal, navigate to the project directory, and run:

```bash
# Activate virtual environment if not already active
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows

# Run with specific config file
streamlit run streamlit_main.py config-owner.json  # For contract owner
streamlit run streamlit_main.py config-user.json   # For regular user
```

**Running Multiple Instances:**
You can run the app with different configurations simultaneously. Streamlit will automatically assign different ports:

```bash
# Terminal 1 - Owner interface
streamlit run streamlit_main.py config-owner.json
# Available at http://localhost:8501

# Terminal 2 - User interface (in new terminal)  
streamlit run streamlit_main.py config-user.json
# Available at http://localhost:8502
```

**Configuration Files:**
- `config-owner.json` - Contract administrator with full privileges
- `config-user.json` - Regular user with limited privileges
- You can also specify any custom config file path

## Project Structure

- `ethereum/` - Smart contracts and Truffle configuration
- `frontend/` - Streamlit application and blockchain interaction scripts
- `start_ganache.py` - Script to start local Ganache blockchain
- `streamlit_main.py` - Main Streamlit application
