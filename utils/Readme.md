## Utils

This folder contains several useful functions for this project.

### Logger

This folder includes loggers for Python, C++, and Bash scripts.

#### Python Logger

To use the Python logger, add the following lines:

```python
from pathlib import Path
package_path = str(Path('/vagrant').resolve())
sys.path.append(package_path)
from utils.logger import Log'''

Replace `/vagrant` with your project folder path if you are not using Vagrant.

Example usage: `logger.write(f"Example Python logger usage")`
The output will include a timestamp followed by the message written to a logfile, whose location is configured in the `.env` file.

### Bash Logger

The Bash logger script is located at `/vagrant/utils/logger.sh`. To use it, run:

```bash
/vagrant/utils/logger.sh "Example Bash logger usage"




This folder contains some useful functions that will be used in this project.

* Logger: This folder contains loggers for both python, C++ and bash script.
 ** Python Logger: To use the python logger include the following lines:
 # Add the following lines to use logger.py
from pathlib import Path
package_path = str(Path('/vagrant').resolve())
sys.path.append(package_path)
from utils.logger import Log

Note that if you do not use vagrant then replace that my project of the folder.

Example usage: logger.write(f"Example python logger usage")
The output will be a time stamp followed by the message written to a logfile whose location is configured in the .env file.

** Bash logger:
The logger bash script is currently located at /vagrant/utils/logger.sh "Finished download and parsing"

Usage /vagrant/utils/logger.sh "Example bash logger usage"


### C++ Logger

Include the C++ logger header file in your code:

```cpp
#include "/vagrant/utils/logger.h"


* C++ logger: #include "/vagrant/utils/logger.h"

initialilze  a logger example Log logger;

example usage:

logger.write("Example C++ logger usage");


