## Utils

This folder contains several useful functions for this project.

### Loggers

We currently have loggers for Python, C++, and Bash scripts.

#### Python Logger

To use the Python logger, add the following lines:

```python
from pathlib import Path
package_path = str(Path('/vagrant').resolve())
sys.path.append(package_path)
from utils.logger import Log
```
Replace `/vagrant` with your project folder path if you are not using Vagrant.

Example usage: `logger.write(f"Example Python logger usage")`
The output will include a timestamp followed by the message written to a logfile, whose location is configured in the `.env` file.

### Bash Logger

The Bash logger script is located at `/vagrant/utils/logger.sh`. To use it, run:

```bash
/vagrant/utils/logger.sh "Example Bash logger usage"
```
The output will include a timestamp followed by the message written to a logfile, whose location is configured in the `.env` file.
Note that this logger function is shared with the Python logger. Any changes made to the Python logger will also affect this logger.

### C++ Logger

Include the C++ logger header file in your code:

```cpp
#include "/vagrant/utils/logger.h"
```
Then initialilze  a logger

```cpp
 Log logger;
```

To use it, run

```cpp
logger.write("Example C++ logger usage");
```
The output will include a timestamp followed by the message written to a logfile, whose location is configured in the `.env` file. Please note that this logger is independent of the Python logger, so any updates or changes need to be made separately.

If you are using this in main.cpp, make sure to compile both main.cpp and logger.cpp. For example, 

```terminal
g++ /vagrant/utils/logger.cpp main.cpp -o output.out
```


