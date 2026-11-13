#include "logger.h"
#include <fstream>
#include <iostream>
#include <ctime>
#include <cstdlib>

// Log file location: $LOG_FILE_PATH if set (see server/.env, same variable
// server/utils/logger.py uses), otherwise "logfile.log" in the working directory.
// Previously hardcoded to /vagrant/logfile.log, which only exists inside the Vagrant VM.
static const char* log_file_path() {
    const char* env_path = std::getenv("LOG_FILE_PATH");
    return (env_path && *env_path) ? env_path : "logfile.log";
}

void Log::write(const std::string& message) {
    std::ofstream file(log_file_path(), std::ios_base::app);
    if (file.is_open()) {
        std::time_t now = std::time(nullptr);
        file << std::ctime(&now) << " - " << message << "\n";
        file.close();
    } else {
        std::cerr << "Unable to open log file: " << log_file_path() << "\n";
    }
}
