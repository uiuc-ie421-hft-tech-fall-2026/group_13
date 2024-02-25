import pandas as pd
import sys
import re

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
    df = pd.read_csv(input_file, compression='gzip')

    # Check if the date format is correct
    if check_date_format(df['COLLECTION_TIME'][0]):
        # Apply the formatting function to the desired column
        df['COLLECTION_TIME'] = df['COLLECTION_TIME'].apply(convert_time_format)
        df.to_csv(output_file, index=False, compression='gzip')
    else:
        print("The date format is incorrect")
        sys.exit(1)

if __name__ == "__main__":
    # Check if the input file and output file are provided
    if len(sys.argv) < 3:
        print("Usage: python convert_to_OneTick.py <input_file.csv.gz> <output_file.csv.gz>")
        sys.exit(1)

    input_file = sys.argv[1]
    output_file = sys.argv[2]

    run_convert_to_OneTick(input_file, output_file)