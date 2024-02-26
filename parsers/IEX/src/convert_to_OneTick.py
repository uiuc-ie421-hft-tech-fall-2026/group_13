import sys
import re
import gzip

def convert_time_format(time_str):
    split_time = time_str.split('.')
    assert len(split_time) == 2, "The time string does not contain a period"

    # Convert the string to a datetime object
    dt = pd.to_datetime(split_time[0])
    
    # Format the datetime object
    formatted_time = dt.strftime('%Y%m%d%H%M%S')+'.'+split_time[1]
    
    return formatted_time

def convert_datetime_drop(time_str):
    cleaned_time = time_str.replace(':', '').replace(',', '').replace(' ', '').replace('-', '')
    return cleaned_time

def check_date_format(date_string):
    pattern = r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{9}$'
    if re.match(pattern, date_string):
        return True
    else:
        return False
    
def run_convert_to_OneTick(input_file, output_file):

    with gzip.open(input_file, 'rt') as f_in, open(output_file, 'w') as f_out:
        first_line = True
        format_check = True
        for line in f_in:
            split_line = line.strip().split(',')
            if first_line:
                f_out.write(','.join(split_line) + '\n')
                first_line = False
            else:
                if format_check:
                    if check_date_format(split_line[0]):
                        format_check = False
                    else:
                        print("The date format is incorrect")
                        sys.exit(1)
                converted_line = [convert_datetime_drop(split_line[0])]+split_line[1:]
                f_out.write(','.join(converted_line) + '\n')

if __name__ == "__main__":
    # Check if the input file and output file are provided
    if len(sys.argv) < 3:
        print("Usage: python convert_to_OneTick.py <input_folder> <output_folder>")
        sys.exit(1)

    input_folder = sys.argv[1]
    output_folder = sys.argv[2]

    import os

    # Get the list of files in the input folder
    files = os.listdir(input_folder)

    # Iterate over the files
    for file in files:
        # Check if the file ends with _trades.csv.gz
        if file.endswith('_trades.csv.gz'):
            # Construct the input and output file paths
            input_file = os.path.join(input_folder, file)
            output_file = os.path.join(output_folder, file.replace('_trades.csv.gz', '_parsed_trades.csv'))

            # Run the conversion function
            run_convert_to_OneTick(input_file, output_file)
