#!/usr/bin/bash

# Define the installation directory within /vagrant and log file path
INSTALL_DIR="/vagrant/OMD"
LOG_FILE="${INSTALL_DIR}/setup.log"

# Ensure the installation directory exists and create the log file
echo "Creating installation directory at ${INSTALL_DIR} and initializing log file..."
mkdir -p "${INSTALL_DIR}"
touch "${LOG_FILE}" # Create the log file if it doesn't exist
echo "Installation directory created and log file initialized." | tee -a "${LOG_FILE}"

# Since we're already working within /vagrant, no need to navigate
echo "Working directory is assumed to be /vagrant." | tee -a "${LOG_FILE}"

# Check if the OneTick tar.gz file exists
if [ -f "one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz" ]; then
    echo "OneTick tar.gz file found. Proceeding with extraction..." | tee -a "${LOG_FILE}"
    # Extract the OneTick tar.gz file into the installation directory
    tar -zxvf one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz -C "${INSTALL_DIR}" | tee -a "${LOG_FILE}"
    echo "Extraction complete." | tee -a "${LOG_FILE}"
else
    echo "OneTick tar.gz file not found. Please ensure it's downloaded to the /vagrant directory." | tee -a "${LOG_FILE}"
    exit 1
fi

# Run OneTick setup script
echo "Running OneTick setup script"
$INSTALL_DIR/one_market_data/one_tick/setup/setup.pl

# Check for the license zip file
# NOTE: the license lives on the prof's dropbox as onetick.zip (NetID/Shibboleth-gated)
# at downloads/onetick/onetick.zip -- NOT onetickdb.zip, which 404s. Older notes had
# the wrong name; keep this in sync with the actual file.
LICENSE_ZIP="onetick.zip"
if [ -f "${LICENSE_ZIP}" ]; then
    echo "License zip file found. Proceeding with extraction..." | tee -a "${LOG_FILE}"
    # Extract the license files into the installation directory's client_data/config
    unzip -o "${LICENSE_ZIP}" -d "${INSTALL_DIR}/client_data/config" | tee -a "${LOG_FILE}"
    echo "License files extracted." | tee -a "${LOG_FILE}"

    # Move the global file to the license_repository directory
    if [ -f "${INSTALL_DIR}/client_data/config/global" ]; then
        echo "Moving the global file to the license_repository directory..." | tee -a "${LOG_FILE}"
        mkdir -p "${INSTALL_DIR}/client_data/config/license_repository"
        mv "${INSTALL_DIR}/client_data/config/global" "${INSTALL_DIR}/client_data/config/license_repository/"
        echo "Global file moved." | tee -a "${LOG_FILE}"
    else
        echo "Global file not found after extraction." | tee -a "${LOG_FILE}"
    fi
else
    echo "License zip file not found. Please ensure it's downloaded to the /vagrant directory." | tee -a "${LOG_FILE}"
    exit 1
fi

	
# Final instructions and logging information
echo "Installation and license configuration script has completed." | tee -a "${LOG_FILE}"
echo "Please ensure to source ~/.bashrc or restart your terminal session to refresh environment variables." | tee -a "${LOG_FILE}"
echo "Refer to the OneTickInstallation&AdministrationGuide.html for more details on license setup/update procedure." | tee -a "${LOG_FILE}"
echo "For detailed execution logs, refer to ${LOG_FILE}." | tee -a "${LOG_FILE}"
