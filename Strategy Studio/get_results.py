import pandas as pd
import numpy as np
import json
import sys
import os
# import time
import matplotlib.pyplot as plt
import warnings
from collections import OrderedDict

class Utils:
    def __init__(self,cra_file,backtest_directory):
        self.cra_file = cra_file
        self.backtest_directory = backtest_directory + '/results/'
        self.extract_unique_id()
        
    def extract_unique_id(self):
        self.unique_id = self.cra_file.split('_')[3]
        print("unique_id is :- ",self.unique_id)
    
    def extract_files(self):
        pnl_file_name = self.backtest_directory + self.cra_file.replace('.cra','_pnl.csv')
        fill_file_name = self.backtest_directory + self.cra_file.replace('.cra','_fill.csv')
        order_file_name = self.backtest_directory + self.cra_file.replace('.cra','_order.csv')
        if os.path.exists(pnl_file_name) and os.path.exists(fill_file_name) and os.path.exists(order_file_name):
            return pd.read_csv(pnl_file_name), pd.read_csv(fill_file_name), pd.read_csv(order_file_name)
        else:
            return None, None, None
        
class PNLAnalytics:
    def __init__(self, pnl_df,unique_id,market_open = '09:30', market_close = '16:00', account_size=1000000, rf = 0.0, daily_stats = False):
        self.account_size = float(account_size)
        self.pnl_df = pnl_df
        self.unique_id = unique_id
        self.days = 1
        self.filter_pnl_df(market_open,market_close)
        self.sharpe_ratio_scale = (252)/np.sqrt(252*6.5*60) # change based on asset - will be 24 instead of 6.5 for equities
        self.sortino_ratio_scale = np.sqrt(252*6.5*60)
        self.rf = rf
        self.calculate_params()
        self.daily = daily_stats
        if daily_stats:
            self.create_individual_dfs()
            self.calculate_daily_params()
            
    def filter_pnl_df(self,market_open,market_close):
        self.pnl_df['Time'] = pd.to_datetime(self.pnl_df['Time'], errors = 'coerce') #, format='%Y-%b-%d %H:%M:%S')
        self.pnl_df['Time'] = pd.to_datetime(self.pnl_df['Time'].values).tz_localize('UTC').tz_convert('America/New_York')
        self.pnl_df.dropna(subset=['Time'], inplace=True)
        market_open = pd.to_datetime(market_open, format='%H:%M').time()
        market_close = pd.to_datetime(market_close, format='%H:%M').time()
        self.pnl_df = self.pnl_df[self.pnl_df['Time'].dt.time.between(market_open, market_close)]
        self.day_list = set(date_object.date() for date_object in self.pnl_df.Time)
        self.days = len(self.day_list)
        
    def create_individual_dfs(self):
        self.pnl_dfs = {}
        for date in self.day_list:
            date = date.strftime('%Y-%m-%d')
            self.pnl_dfs[date] = self.pnl_df[self.pnl_df['Time'].dt.date == pd.to_datetime(date).date()]
            self.pnl_dfs[date].loc[:, 'Cumulative PnL'] = self.pnl_dfs[date]['Cumulative PnL'] - self.pnl_dfs[date].loc[self.pnl_dfs[date].index[0], 'Cumulative PnL']
            
    def create_pnl_stats(self,df):
        df = df.copy()
        df.loc[:, 'account_value'] = df['Cumulative PnL'] + self.account_size
        df.loc[:, 'PnL'] = df['Cumulative PnL'].diff().fillna(0)
        df.loc[:, 'cumulative_pnl_percentage'] = ((df['account_value'] / self.account_size)-1)
        df.loc[:, 'returns'] = df['account_value'].pct_change().fillna(0)
        return df

    def calculate_sharpe_ratio(self,df,scale = 1):
        # Adjust risk-free rate for the number of periods
        return (self.sharpe_ratio_scale*(df.loc[df.index[-1], 'Cumulative PnL'] - df.loc[df.index[0], 'Cumulative PnL'])-self.rf)/(np.std(df.account_value)*scale)
    
    def calculate_sortino_ratio(self, df , scale = 1):
        downside_returns = df['returns'][df['returns'] < 0]
        downside_deviation = np.sqrt(np.mean(np.square(downside_returns)))
        excess_returns = df['returns']
        return (np.mean(excess_returns) * self.sortino_ratio_scale - self.rf) / (downside_deviation*scale) if downside_deviation != 0 else np.nan

    def calculate_max_drawdown(self,df):
        df = df.copy()
        df.loc[:, 'drawdown'] = (df['account_value'] - df['account_value'].cummax()) / df['account_value'].cummax()
        return df['drawdown'].min() , df
    
    def calculate_params(self):
        self.pnl_df = self.create_pnl_stats(self.pnl_df)
        self.sharpe = self.calculate_sharpe_ratio(self.pnl_df, self.days)
        self.sortino = self.calculate_sortino_ratio(self.pnl_df, self.days)
        self.max_drawdown, self.pnl_df = self.calculate_max_drawdown(self.pnl_df)
        
    def calculate_daily_params(self):
        self.daily_stats = {}
        for date in self.pnl_dfs.keys():
            self.pnl_dfs[date] = self.create_pnl_stats(self.pnl_dfs[date])
            self.daily_stats[date] = {}
            self.daily_stats[date]['sharpe'] = self.calculate_sharpe_ratio(self.pnl_dfs[date])
            self.daily_stats[date]['sortino'] = self.calculate_sortino_ratio(self.pnl_dfs[date])
            self.daily_stats[date]['max_drawdown'], self.pnl_dfs[date] = self.calculate_max_drawdown(self.pnl_dfs[date])
            
    def create_pnl_plots(self,directory,text_to_add = ''):
        
        def add_text_to_figure(figure, text):
            figure.text(0.5, 0.01, text, ha='center', fontsize=12, color='grey')
            
        def plot_helper(y,axs,title,xlabel,ylabel):
            axs.plot(np.arange(len(y)),y)
            axs.set_title(title)
            axs.set_xlabel(xlabel)
            axs.set_ylabel(ylabel)
            axs.grid(True)
            
        def hist_helper(y, axis, title,xlabel,ylabel, bins=50):
            axis.hist(y, bins=50)
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            axis.grid(True)
            
        fig, axs = plt.subplots(3,1, figsize=(20, 40))
        plot_helper(self.pnl_df['account_value'], axs[0], 'Account Value Over Time', 'Time', 'Account Value')
        
        title = 'returns vs drawdowns'
        plot_helper(self.pnl_df['cumulative_pnl_percentage'], axs[1], title, 'Time', 'Cumulative PnL Percentage')
        plot_helper(self.pnl_df['drawdown'], axs[1], title, 'Time', 'Cumulative PnL Percentage')
        
        hist_helper(self.pnl_df['returns'], axs[2], 'Returns Distribution', 'Returns', 'Frequency')
        
        add_text_to_figure(fig, text_to_add + ':- total stats')
        plt.tight_layout()
        directory = directory + 'result_plots/'
        os.makedirs(directory, exist_ok=True)
        file_path = os.path.join(directory, self.unique_id + 'results_plot.png')
        plt.savefig(file_path)
        
        # Additional plots
        if self.daily:
            
            # account value plots
            fig, axs = plt.subplots(self.days,1, figsize=(20, 20))
            for i,date in enumerate(self.day_list):
                date = date.strftime('%Y-%m-%d')
                plot_helper(self.pnl_dfs[date]['account_value'], axs[i], 'Account Value Over Time', 'Time', 'Account Value')
            add_text_to_figure(fig, text_to_add + ' Daily Account Value Over Time')
            plt.tight_layout()
            # Save additional plots
            additional_file_path = os.path.join(directory, self.unique_id + '_av.png')
            plt.savefig(additional_file_path)
            
            # returns vs drawdowns
            fig, axs = plt.subplots(self.days,1, figsize=(20, 20))
            for i,date in enumerate(self.day_list):
                date = date.strftime('%Y-%m-%d')
                title = 'returns vs drawdowns'
                plot_helper(self.pnl_dfs[date]['cumulative_pnl_percentage'], axs[i], title, 'Time', 'Cumulative PnL Percentage')
                plot_helper(self.pnl_dfs[date]['drawdown'], axs[i], title, 'Time', 'Cumulative PnL Percentage')
            add_text_to_figure(fig, text_to_add + ' Daily Returns vs Drawdowns')
            plt.tight_layout()
            # Save additional plots
            additional_file_path = os.path.join(directory, self.unique_id + '_rvd.png')
            plt.savefig(additional_file_path)
            
            # returns distribution
            fig, axs = plt.subplots(self.days,1, figsize=(20, 20))
            for i,date in enumerate(self.day_list):
                date = date.strftime('%Y-%m-%d')
                title = 'Returns Distribution'
                hist_helper(self.pnl_dfs[date]['returns'], axs[i], title, 'Returns', 'Frequency')
            add_text_to_figure(fig, text_to_add + ' Daily Returns Distribution')
            plt.tight_layout()
            # Save additional plots
            additional_file_path = os.path.join(directory, self.unique_id + '_rd.png')
            plt.savefig(additional_file_path)
            
            
    def append_data_to_json(self,directory, parameters,name = 'results.json',latest_commit_id = "None"):
        file_path = os.path.join(directory, name)
        parameters = parameters.split('|')
        parameters = {parameter.split('=')[0]:parameter.split('=')[1] for parameter in parameters}
        date_list = [date.isoformat() for date in self.day_list]
        new_data = {self.unique_id: {'commit_id':str(latest_commit_id),
                                     'total pnl': self.pnl_df['Cumulative PnL'].values[-1],
                                     'total returns': self.pnl_df['account_value'].values[-1],
                                     'sharpe': self.sharpe,
                                     'sortino': self.sortino,
                                     'max_drawdown': self.max_drawdown,
                                     'parameters': parameters,
                                     'dates': date_list,
                                     'daily_stats': self.daily_stats if self.daily else None}}
        print("new_data is :- ",new_data)
    # Read existing data and merge with new data, placing new data first
        if os.path.exists(file_path):
            with open(file_path, 'r') as file:
                data = json.load(file, object_pairs_hook=OrderedDict)
            # Prepend new data by creating a new OrderedDict that starts with new_data
            updated_data = OrderedDict()
            updated_data.update(new_data)  # Insert new data first
            updated_data.update(data)      # Add existing data
            data = updated_data
        else:
            data = OrderedDict(new_data)

        # Write the updated data back to the JSON file
        with open(file_path, 'w') as file:
            json.dump(data, file, indent=4)

        print("Data appended to:", file_path)


if __name__ == '__main__':

    print("Arguments are :- ",sys.argv)
    
    cra_file = sys.argv[1]
    output_dir = sys.argv[2]
    parameters = sys.argv[3]
    account_size = sys.argv[4]
    daily_stats = sys.argv[5]
    name = sys.argv[6]
    latest_commit_id = sys.argv[7]
    
    utils = Utils(cra_file,output_dir)
    pnl_df, fill_df, order_df = utils.extract_files()
    pnl_analytics = PNLAnalytics(pnl_df,utils.unique_id,account_size=account_size,daily_stats=daily_stats)
    pnl_analytics.append_data_to_json(output_dir,parameters,name,latest_commit_id)
    pnl_analytics.create_pnl_plots(output_dir)
    print("Results have been successfully generated")