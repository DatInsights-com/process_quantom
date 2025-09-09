# Author: Yann Dufour
# Company: DatInsight, https://datinsights.com/
# Date: June 6, 2025
# Version: 1.0

import os
import sys
from datinsights import full_analysis, scandir_fast
from concurrent.futures import ProcessPoolExecutor


def main():
    # folder containing the data
    path_folder = sys.argv[1]
    # specify the name tag of the images to process (usually '_RAW.tif')
    ext_file = sys.argv[2]
    # allocate the number of CPUs for parallel processing
    cpu_count = int((os.cpu_count() + 1) / 2)

    # folder will be scanned to find valid experiments to process
    # valid folders must contain a .csv file containing the experimental
    # metadata and named the same as the folder name
    folders, files = scandir_fast(path_folder, ext_file)
    folders_csv = set(
        [
            f
            for f in folders
            if os.path.isfile(os.path.join(f, os.path.split(f)[1] + ".csv"))
        ]
    )
    folders_raw = set([os.path.split(f)[0] for f in files])
    folders_valid = folders_csv.intersection(folders_raw)
    folders_invalid = folders_csv.union(folders_raw).difference(folders_valid)

    if folders_invalid:
        print(
            "\nThe following folders are missing RAW or metadata files:\n"
            + "\n".join(folders_invalid)
        )

    print("\nNumber of folders to process: " + str(len(folders_valid)) + "\n")
    print("Starting parallel processing with #CPUs: " + str(cpu_count) + "\n")

    # each folder is entered to a parallel processing queue
    with ProcessPoolExecutor(max_workers=cpu_count) as executor:
        list(executor.map(full_analysis, folders_valid))

    print("All done!\n")


if __name__ == "__main__":
    main()
