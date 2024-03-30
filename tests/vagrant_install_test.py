import unittest
import subprocess

class TestDependenciesInstalled(unittest.TestCase):
    def test_python3_installed(self):
        try:
            subprocess.run(["python3", "--version"], check=True, stdout=subprocess.PIPE)
        except FileNotFoundError:
            self.fail("Python 3 is not installed")

    def test_python3_pip_installed(self):
        try:
            subprocess.run(["python3", "-m", "pip", "--version"], check=True, stdout=subprocess.PIPE)
        except FileNotFoundError:
            self.fail("python3-pip is not installed")

    def test_pandas_installed(self):
        try:
            subprocess.run(["python3", "-c", "import pandas"], check=True, stdout=subprocess.PIPE)
        except subprocess.CalledProcessError:
            self.fail("pandas is not installed")

    def test_tqdm_installed(self):
        try:
            subprocess.run(["python3", "-c", "import tqdm"], check=True, stdout=subprocess.PIPE)
        except subprocess.CalledProcessError:
            self.fail("tqdm is not installed")

    def test_unzip_installed(self):
        try:
            subprocess.run(["unzip", "-h"], check=True, stdout=subprocess.PIPE)
        except FileNotFoundError:
            self.fail("unzip is not installed")

    def test_python_dotenv_installed(self):
        try:
            subprocess.run(["python3", "-c", "import dotenv"], check=True, stdout=subprocess.PIPE)
        except subprocess.CalledProcessError:
            self.fail("python-dotenv is not installed")

if __name__ == '__main__':
    unittest.main()
