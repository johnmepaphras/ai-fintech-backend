import os
import pandas as pd
from typing import Dict
from pathlib import Path

def load_excel_files(folder_path: str, 
                     sheet_name: str | int = 0,
                     ignore_files: list[str] = None,
                     file_pattern: str = "*.xlsx") -> Dict[str, pd.DataFrame]:
    """
    Load all Excel files from a specified folder into individual DataFrames.
    The DataFrame keys will match the file names (without extension).
    
    Args:
        folder_path (str): Path to the folder containing Excel files
        sheet_name (str | int, optional): Sheet to read. Defaults to 0 (first sheet)
        ignore_files (list[str], optional): List of filenames to ignore. Defaults to None
        file_pattern (str, optional): Pattern to match files. Defaults to "*.xlsx"
        
    Returns:
        Dict[str, pd.DataFrame]: Dictionary of DataFrames with filenames as keys
        
    Example:
        >>> dfs = load_excel_files("data/excel_files")
        >>> # Access specific DataFrame
        >>> df_sales = dfs['sales']
        >>> # List all available DataFrames
        >>> print(dfs.keys())
    """
    # Convert folder path to Path object
    folder = Path(folder_path)
    
    # Initialize dictionary to store DataFrames
    dataframes = {}
    
    # Initialize ignore_files if None
    ignore_files = ignore_files or []
    
    try:
        # Verify folder exists
        if not folder.exists():
            raise FileNotFoundError(f"Folder not found: {folder_path}")
        
        # Get all Excel files in the folder
        excel_files = list(folder.glob(file_pattern))
        
        if not excel_files:
            raise FileNotFoundError(f"No Excel files found in {folder_path}")
        
        # Load each Excel file
        for file_path in excel_files:
            # Skip if file should be ignored
            if file_path.name in ignore_files:
                continue
                
            try:
                # Get filename without extension to use as key
                file_name = file_path.stem
                
                # Load Excel file into DataFrame
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                
                # Store DataFrame with filename as key
                dataframes[file_name] = df
                
                print(f"Successfully loaded: {file_name}")
                
            except Exception as e:
                print(f"Error loading {file_path.name}: {str(e)}")
                continue
        
        if not dataframes:
            raise ValueError("No DataFrames were successfully loaded")
            
        return dataframes
    
    except Exception as e:
        print(f"Error in load_excel_files: {str(e)}")
        return {}

# Example usage and testing function
def test_excel_loader():
    """
    Test the excel loader with example files.
    """
    # Example structure for test files:
    # data/
    # ├── sales.xlsx
    # ├── inventory.xlsx
    # └── customers.xlsx
    
    try:
        # Load all Excel files
        dfs = load_excel_files(
            folder_path="data",
            ignore_files=["temp.xlsx", "~$temp.xlsx"]  # Ignore temporary files
        )
        
        # Print information about loaded DataFrames
        print("\nLoaded DataFrames:")
        for name, df in dfs.items():
            print(f"\nDataFrame: {name}")
            print(f"Shape: {df.shape}")
            print(f"Columns: {df.columns.tolist()}")
            print(f"First few rows:")
            print(df.head(2))
            
    except Exception as e:
        print(f"Error in test: {str(e)}")

"""
if __name__ == "__main__":
    test_excel_loader()
"""