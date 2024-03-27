import datetime

class Log:
    def write(self, message):
        with open('logfile.txt', 'a') as file:
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            file.write(f'{timestamp} - {message}\n')

# Example usage
#logger = Log()
#logger.write('This is a log message.')
