# Author: Yann Dufour
# Company: DatInsight, https://datinsights.com/
# Date: June 6, 2025
# Version: 1.0

import os
import numpy as np
import skimage as ski
import sklearn as skl
import scipy as sci
import matplotlib.pyplot as plt
import PIL as pil
import pandas as pd
import seaborn as sns
from datetime import datetime

# functions necessary to process the images produced by
# QUANTOM Tx from Logos Biosystems


# scan files in directories and subdirectories
# dir: starting path
# ext: file extension to target
# returns a list of valid paths and valid files
def scandir_fast(dir, ext):
    subdirectories, files = [], []
    for f in os.scandir(dir):
        if f.is_dir():
            subdirectories.append(f.path)
        if f.is_file():
            if f.name.endswith(ext):
                files.append(f.path)
    for dir in list(subdirectories):
        sf, f = scandir_fast(dir, ext)
        subdirectories.extend(sf)
        files.extend(f)
    return (subdirectories, files)


# read all image files with .ext in a directory, read image header
# dir: directory containing images
# ext: file extension to target
# returns a list of image arrays and a list of metadata dictionaries
def read_images(dir, ext):
    files = os.scandir(dir)
    files = [f for f in files if (f.is_file() and f.name.endswith(ext))]
    image_collection = []
    metadata_collection = []
    for f in files:
        with pil.Image.open(f) as img:
            image_collection.append(np.array(img))
            meta_dict = {pil.TiffTags.TAGS[key]: img.tag[key][0] for key in img.tag_v2}
            for item in meta_dict["ImageDescription"].split(","):
                key, val = item.split("=")
                try:
                    val = float(val)
                except ValueError:
                    pass
                meta_dict[key] = val
            del meta_dict["ImageDescription"]
            meta_dict["FileName"] = f.name
            meta_dict["ImageNumber"] = int(
                "".join(char for char in f.name if char.isdigit())
            )
            meta_dict["Entropy"] = ski.measure.shannon_entropy(np.array(img))
            meta_dict["Blur"] = ski.measure.blur_effect(np.array(img))
            meta_dict["Experiment"] = os.path.split(dir)[1]
            meta_dict["Outlier"] = False
            metadata_collection.append(meta_dict)
    # print('Number of RAW images found: ' + str(len(image_collection)))
    return (image_collection, metadata_collection)


# read the metadata file produced by the machine for the experiment
# filename: metadata file
# returns a dictionary for the directory metadata, the detection data and
# the focus metadata produced by Logos Biosystems
def read_logos_metadata(filename):
    with open(filename) as f:
        lines = f.read().splitlines()
    ind_data = [line.startswith("#image") for line in lines].index(True)
    ind_field = [line.startswith("#field") for line in lines].index(True)

    metadata_directory = {}
    for k in range(ind_data):
        key, data = lines[k].split(",")
        metadata_directory[key] = data

    data_header = lines[ind_data].split(",")
    data_logos_detection = {key: [] for key in data_header}
    for k in range(ind_data + 1, ind_field):
        data = lines[k].split(",")
        for kk in range(len(data)):
            data_logos_detection[data_header[kk]].append(data[kk])

    focus_header = lines[ind_field].split(",")
    data_logos_focus = {key: [] for key in focus_header}
    for k in range(ind_field + 1, len(lines)):
        data = lines[k].split(",")
        for kk in range(len(data)):
            data_logos_focus[focus_header[kk]].append(data[kk])

    return (metadata_directory, data_logos_detection, data_logos_focus)


# process an image to remove low frequency and high frequency noise
# image: image array to process
# metadata: metadata of the image to be populated
# cutoff_low: low frequency cutoff to extract background
# cutoff_high: high frequency cutoff to remove noise
# padding: pixel padding added to the edge of the image to avoid artifacts
# bias: camera pixel value bias if any
# returns a bandpass filtered image and image statistics in metadata
def filter_bandpass(
    image, metadata, cutoff_low=0.00025, cutoff_high=0.5, padding=128, bias=0
):
    image_butter_low = ski.filters.butterworth(
        image - bias, high_pass=False, npad=padding, cutoff_frequency_ratio=cutoff_low
    )
    image_calibrated = (
        (image - bias)
        / (image_butter_low - bias)
        * np.mean((image_butter_low - bias).flatten())
    )
    image_butter_high = ski.filters.butterworth(
        image_calibrated,
        high_pass=True,
        npad=padding,
        cutoff_frequency_ratio=cutoff_low,
    )
    image_butter_band = ski.filters.butterworth(
        image_butter_high,
        high_pass=False,
        npad=padding,
        cutoff_frequency_ratio=cutoff_high,
    )
    metadata["low_pass_mean"] = np.mean(image_butter_low.flatten())
    metadata["low_pass_std"] = np.std(image_butter_low.flatten())
    metadata["low_pass_skew"] = sci.stats.skew(image_butter_low.flatten())
    metadata["low_pass_kurtosis"] = sci.stats.kurtosis(image_butter_low.flatten())
    metadata["high_pass_mean"] = np.mean(image_butter_high.flatten())
    metadata["high_pass_std"] = np.std(image_butter_high.flatten())
    metadata["high_pass_skew"] = sci.stats.skew(image_butter_high.flatten())
    metadata["high_pass_kurtosis"] = sci.stats.kurtosis(image_butter_high.flatten())
    metadata["band_pass_mean"] = np.mean(image_butter_band.flatten())
    metadata["band_pass_std"] = np.std(image_butter_band.flatten())
    metadata["band_pass_skew"] = sci.stats.skew(image_butter_band.flatten())
    metadata["band_pass_kurtosis"] = sci.stats.kurtosis(image_butter_band.flatten())
    return (image_butter_band, metadata)


# normalize pixel intensity on a log scale for visualization
def log_normalize_image(image):
    return np.log10(image - np.min(image.flatten()) + 1)


# calculate the background pixel intensity from a gaussian mixture model to
# create a mask of the fluorescence signal
# images that appear different from the rest are flagged and excluded from
# the background estimation
# image_collection: all the image arrays from a experiment
# metadata: image metadata to populate
# sigma: number of standard deviation from background intensities
# to select fluorescence signal
# returns a mask for the detected signal, image metadata, and a dictionary
# for the background model parameters
def threshold_background(image_collection, metadata, sigma=6):
    keys = [
        "Entropy",
        "band_pass_mean",
        "band_pass_std",
        "low_pass_mean",
        "low_pass_std",
    ]
    # 'low_pass_mean','low_pass_std','low_pass_skew'
    data = np.empty((len(metadata), len(keys)))
    for i in range(len(metadata)):
        data[i, :] = np.asarray([metadata[i].get(key) for key in keys])
    mean, cov = sci.stats.multivariate_normal.fit(data)
    for i, data_test in enumerate(data):
        y = data_test - mean
        r2 = np.dot(np.dot(y, np.linalg.inv(cov)), y.T)
        if sci.stats.chi2.logsf(r2, len(y)) < np.log(0.15):
            metadata[i]["Outlier"] = True
    image_selected = [
        image
        for i, image in enumerate(image_collection)
        if not (metadata[i]["Outlier"])
    ]
    image_all = np.random.choice(
        np.concatenate(image_selected).flatten(), size=1000000, replace=False
    ).reshape(-1, 1)
    gm = skl.mixture.GaussianMixture(
        n_components=2, weights_init=[0.999, 0.001], means_init=[[0], [255]]
    ).fit(image_all)
    index_background = np.argmax(gm.weights_)
    threshold = (
        sigma * np.sqrt(gm.covariances_[index_background][0][0])
        + gm.means_[index_background][0]
    )
    thresh_dict = {
        "threshold": threshold,
        "weight": gm.weights_[index_background],
        "mean": gm.means_[index_background][0],
        "variance": gm.covariances_[index_background][0][0],
    }
    mask_all = [m > threshold for m in image_collection]
    return (mask_all, metadata, thresh_dict)


# remove small features from detected objects masks and dilate the mask to
# include surrounding pixels
# mask: original mask to clean up
# radius: radius below which objects are removed from the mask
# expand: number of pixels to dilate the clean mask
# returns a clean and dilated mask array
def mask_clean(mask, radius=1.5, expand=5):
    disk = ski.morphology.disk(radius)
    mask_opened = ski.morphology.binary_opening(mask, footprint=disk)
    mask_closed = ski.morphology.binary_closing(mask_opened, footprint=disk)
    mask_labels = ski.measure.label(mask_closed)
    mask_labels_dilated = ski.segmentation.expand_labels(mask_labels, expand)
    return mask_labels_dilated


# shrink the mask using pixel intensities to accurately reflect the boundaries
# of fluorescent objects
# mask_labels: mask to process
# image: pixel intensity array
# expand: number of pixels to dilate the mask and capture surrounding pixels
# returns a mask reflecting object size and a mask capturing bleeding
# fluorescent signal
def mask_mid_intensity(mask_labels, image, expand=7):
    labels = np.unique(mask_labels.flatten())
    labels = [lab for lab in labels if lab > 0]
    mask_labels_adjusted = np.zeros_like(mask_labels)
    for lab in labels:
        mask_int = image >= np.max(image[mask_labels == lab]) / 2
        mask_label = mask_labels == lab
        mask_labels_adjusted[np.logical_and(mask_int, mask_label)] = 1
    # mask_labels_adjusted = ski.measure.label(mask_labels_adjusted)
    mask_labels_adjusted = ski.segmentation.watershed(
        -ski.filters.gaussian(image, sigma=2), mask=mask_labels_adjusted, connectivity=2
    )
    mask_labels_dilated = ski.segmentation.expand_labels(
        mask_labels_adjusted, distance=expand
    )
    return (mask_labels_adjusted, mask_labels_dilated)


# extract various parameters from each fluorescent objects using masks and
# pixel intensities
# masks_adjusted: a collection of masks reflecting object boundaries
# masks_dilated: a collection of masks to capture bleeding fluorescent signal
# images_bandpass: a collection of arrays with pixel intensities
# metadata: images metadata
# logos_detection: detection data provided by Logos Biosystems
# metadata_directory: metadata of the experiment
# returns a dataframe with the parameters of all the detected fluorescent
# objects and the populated metadata with additional statistics
def extract_region_properties(
    masks_adjusted,
    masks_dilated,
    images_bandpass,
    metadata,
    logos_detection,
    metadata_directory,
    pixel_size=100 / 266,  # based on the logos scale bar 100 um for 266 pixels
):
    obj_image = {}
    for k in range(len(masks_adjusted)):
        logos_detection_index = [
            i
            for i, x in enumerate(logos_detection["#image"])
            if int(x) == metadata[k]["ImageNumber"]
        ]
        logos_label = [
            masks_adjusted[k][
                int(logos_detection["y"][i]), int(logos_detection["x"][i])
            ]
            for i in logos_detection_index
        ]
        obj_props = ski.measure.regionprops_table(
            masks_adjusted[k],
            images_bandpass[k],
            properties=(
                "label",
                "area",
                "axis_major_length",
                "centroid_weighted",
                "equivalent_diameter_area",
                "intensity_max",
                "intensity_mean",
                "intensity_min",
                "intensity_std",
                "orientation",
                "solidity",
                "perimeter",
                "num_pixels",
                "euler_number",
            ),
            spacing=(pixel_size, pixel_size),
        )
        coordinates = list(
            map(
                list,
                zip(
                    obj_props["centroid_weighted-0"],
                    obj_props["centroid_weighted-1"],
                ),
            )
        )
        if len(coordinates) > 5:
            neighbors = skl.neighbors.NearestNeighbors(n_neighbors=6).fit(coordinates)
            distance_neighbors, _ = neighbors.kneighbors(coordinates)
            obj_props["mean_distance_5_neighbors"] = [
                np.mean(neighbor[1:]) for neighbor in distance_neighbors
            ]
        else:
            obj_props["mean_distance_5_neighbors"] = [np.nan] * len(coordinates)

        obj_props_dilated = ski.measure.regionprops_table(
            masks_dilated[k],
            images_bandpass[k],
            properties=("label", "intensity_mean", "num_pixels"),
            spacing=(pixel_size, pixel_size),
        )
        obj_props["intensity_total"] = (
            obj_props_dilated["intensity_mean"] * obj_props_dilated["num_pixels"]
        )
        obj_props["intensity_cv"] = np.divide(
            obj_props["intensity_std"], obj_props["intensity_mean"]
        )
        obj_props["axis_minor_length"] = 2 * (
            obj_props["area"] / (np.pi * obj_props["axis_major_length"] / 2)
        )
        obj_props["eccentricity"] = np.sqrt(
            1
            - (
                np.square((obj_props["axis_minor_length"] / 2))
                / np.square((obj_props["axis_major_length"] / 2))
            )
        )
        obj_props["volume_approx"] = (
            (4 / 3) * obj_props["area"] * (obj_props["axis_minor_length"] / 2)
        )
        obj_props["logos_index"] = [np.nan] * len(obj_props["label"])
        obj_props["logos_x"] = [np.nan] * len(obj_props["label"])
        obj_props["logos_y"] = [np.nan] * len(obj_props["label"])
        obj_props["logos_size"] = [np.nan] * len(obj_props["label"])
        obj_props["logos_roundness"] = [np.nan] * len(obj_props["label"])
        obj_props["image_number"] = [metadata[k]["ImageNumber"]] * len(
            obj_props["label"]
        )
        obj_props["flag_image"] = [metadata[k]["Outlier"]] * len(obj_props["label"])
        for i, l in enumerate(logos_label):
            j = np.where(obj_props["label"] == l)[0]
            if l > 0 and np.isnan(obj_props["logos_index"][j[0]]):
                obj_props["logos_index"][j[0]] = int(logos_detection["index"][i])
                obj_props["logos_x"][j[0]] = int(logos_detection["x"][i])
                obj_props["logos_y"][j[0]] = int(logos_detection["y"][i])
                obj_props["logos_size"][j[0]] = float(logos_detection["size"][i])
                obj_props["logos_roundness"][j[0]] = float(
                    logos_detection["roundness"][i]
                )
            else:
                obj_props["image_number"].append(metadata[k]["ImageNumber"])
                obj_props["flag_image"].append(metadata[k]["Outlier"])
                obj_props["logos_index"].append(int(logos_detection["index"][i]))
                obj_props["logos_x"].append(int(logos_detection["x"][i]))
                obj_props["logos_y"].append(int(logos_detection["y"][i]))
                obj_props["logos_size"].append(float(logos_detection["size"][i]))
                obj_props["logos_roundness"].append(
                    float(logos_detection["roundness"][i])
                )
                for key in obj_props.keys():
                    if len(obj_props[key]) < len(obj_props["image_number"]):
                        if not isinstance(obj_props[key], list):
                            obj_props[key] = obj_props[key].tolist()
                        obj_props[key].append(np.nan)
        for key in obj_props.keys():
            if not isinstance(obj_props[key], list):
                obj_props[key] = obj_props[key].tolist()
            if key in obj_image:
                obj_image[key].extend(obj_props[key])
            else:
                obj_image[key] = obj_props[key]
        metadata[k]["objects_detected"] = len(obj_props["label"])
        if metadata[k]["objects_detected"] > 0:
            metadata[k]["objects_mean_fluorescence"] = np.nanmean(
                obj_props["intensity_total"]
            )
            metadata[k]["objects_std_fluorescence"] = np.nanstd(
                obj_props["intensity_total"]
            )
            metadata[k]["objects_mean_area"] = np.nanmean(obj_props["area"])
            metadata[k]["objects_std_area"] = np.nanstd(obj_props["area"])
        else:
            metadata[k]["objects_mean_fluorescence"] = np.nan
            metadata[k]["objects_std_fluorescence"] = np.nan
            metadata[k]["objects_mean_area"] = np.nan
            metadata[k]["objects_std_area"] = np.nan
    obj_image["experiment"] = [metadata_directory["Name"]] * len(
        obj_image["image_number"]
    )
    obj_image["date_time"] = [metadata_directory["Date-Time"]] * len(
        obj_image["image_number"]
    )
    obj_image["LED level"] = [metadata_directory["LED level"]] * len(
        obj_image["image_number"]
    )
    return (obj_image, metadata)


# detect rings caused by out of focus fluorescent objects
# images: arrays of pixel intensities
# masks: masks for fluorescent objects
# radii: tuple of radii to create rings of alternating pixel intensities
# threshold: threshold for the detection of rings using pattern matching
# returns a list of objects that overlap with out of focus rings and the
# coordinates of the rings
def detect_oof_rings(images, masks, radii=(23, 16, 10, 5, 2), threshold=0.35):
    labels_ring = []
    rings_coordinates = []
    shape = np.astype(np.ones(2) * (radii[0] * 2 - 1), np.uint8)
    rr1, cc1 = ski.draw.disk((radii[0] - 1, radii[0] - 1), radii[0], shape=shape)
    rr2, cc2 = ski.draw.disk((radii[0] - 1, radii[0] - 1), radii[1], shape=shape)
    rr3, cc3 = ski.draw.disk((radii[0] - 1, radii[0] - 1), radii[2], shape=shape)
    rr4, cc4 = ski.draw.disk((radii[0] - 1, radii[0] - 1), radii[3], shape=shape)
    rr5, cc5 = ski.draw.disk((radii[0] - 1, radii[0] - 1), radii[4], shape=shape)
    template1 = np.zeros(shape, dtype=np.uint8)
    template2 = np.zeros(shape, dtype=np.uint8)
    template1[rr1, cc1] = 1
    template2[rr1, cc1] = 0
    template1[rr2, cc2] = 0
    template2[rr2, cc2] = 1
    template1[rr3, cc3] = 1
    template2[rr3, cc3] = 0
    template1[rr4, cc4] = 0
    template2[rr4, cc4] = 1
    template1[rr5, cc5] = 1
    template2[rr5, cc5] = 0
    template1 = ski.filters.gaussian(template1)
    template2 = ski.filters.gaussian(template2)
    for k in range(len(images)):
        features1 = ski.feature.match_template(images[k], template1, pad_input=True)
        features2 = ski.feature.match_template(images[k], template2, pad_input=True)
        features = np.maximum(features1, features2)
        centers = ski.feature.peak_local_max(features, threshold_abs=threshold)
        labels = []
        coords = []
        for c in centers:
            circy, circx = ski.draw.disk((c[0], c[1]), radii[0], shape=images[k].shape)
            lab = masks[k][circy, circx]
            labels = list(set(labels + list(np.ndarray.flatten(lab[np.nonzero(lab)]))))
            coords.append([c[0], c[1], radii[0]])
        labels_ring.append(labels)
        rings_coordinates.append(coords)
    return (labels_ring, rings_coordinates)


# add flags for objects overlapping with out of focus rings in the dataframe
# data: dataframe for the parameters of each fluorescent object
# label_rings: label of objects overlapping with out of focus rings
# metadata: image metadata
# returns the full dataframe with updated flags
def flag_oof_rings(data, label_rings, metadata):
    data["flag_ring"] = [False] * len(data["label"])
    for k in range(len(label_rings)):
        if label_rings[k]:
            image_number = metadata[k]["ImageNumber"]
            lab = set([i for i, x in enumerate(data["label"]) if x in label_rings[k]])
            n = set(
                [i for i, x in enumerate(data["image_number"]) if x == image_number]
            )
            for idx in list(lab & n):
                data["flag_ring"][idx] = True
    data["flag_ring"] = [
        a or b for a, b in zip(data["flag_ring"], [x < 1 for x in data["euler_number"]])
    ]
    return data


# add flags for objects that have saturated pixel intensities in the dataframe
# data: dataframe for the parameters of each fluorescent object
# images: arrays of pixel intensities
# masks: labeled masks for object boundaries
# metadata: image metadata
# returns the full dataframe with updated flags
def flag_saturated_intensity(data, images, masks, metadata):
    data["flag_saturated"] = [False] * len(data["label"])
    for k in range(len(images)):
        labels, counts = np.unique(
            np.where(images[k] >= 255, masks[k], 0).flatten(), return_counts=True
        )
        labels = labels[(counts > 1) & (labels > 0)]
        image_number = metadata[k]["ImageNumber"]
        lab = set([i for i, x in enumerate(data["label"]) if x in labels])
        n = set([i for i, x in enumerate(data["image_number"]) if x == image_number])
        for idx in list(lab & n):
            data["flag_saturated"][idx] = True
    return data


# add flags for objects that touch the border of the image
# data: dataframe for the parameters of each fluorescent object
# masks: labeled masks for object boundaries
# metadata: image metadata
# returns the full dataframe with updated flags
def flag_border(data, masks, metadata):
    data["flag_border"] = [False] * len(data["label"])
    for k, mask in enumerate(masks):
        image_number = metadata[k]["ImageNumber"]
        labels = set(np.unique(mask[np.nonzero(mask)]))
        mask_no_border = ski.segmentation.clear_border(mask)
        labels_border = labels - set(
            np.unique(mask_no_border[np.nonzero(mask_no_border)])
        )
        lab = set([i for i, x in enumerate(data["label"]) if x in labels_border])
        n = set([i for i, x in enumerate(data["image_number"]) if x == image_number])
        for idx in list(lab & n):
            data["flag_border"][idx] = True
    return data


# save processed images and mask in the experiment directory
# metadata: image metadata
# images: bandpass filtered images
# masks: masks for detected fluorescent objects
# masks_dilated: dilated masks for detected fluorescent objects
# rings_coordinates: coordinates for the out of focus rings detected in each imag
# directory: path in which files will be saved
# returns nothing
def save_processed_images(
    metadata, images, masks, masks_dilated, rings_coordinates, directory
):
    min_int, max_int = zip(
        *[(np.min(x.flatten()), np.max(x.flatten())) for x in images]
    )
    min_int, max_int = (np.min(min_int), np.max(max_int))
    for k in range(len(metadata)):
        image_log = (
            255 * np.log10(images[k] - min_int + 1) / np.log10(max_int - min_int + 1)
        ).astype(np.uint8)
        pil.Image.fromarray(image_log).save(
            os.path.join(directory, "{:02}_LOG.png".format(metadata[k]["ImageNumber"]))
        )
        image_mask = (255 * ski.color.label2rgb(masks[k])).astype(np.uint8)
        pil.Image.fromarray(image_mask).save(
            os.path.join(directory, "{:02}_MASK.png".format(metadata[k]["ImageNumber"]))
        )
        image_outline = np.where(
            (ski.segmentation.find_boundaries(masks[k], mode="outer")) > 0,
            200,
            (image_log / 2).astype(np.uint8),
        ).astype(np.uint8)
        image_outline_dilated = np.where(
            (ski.segmentation.find_boundaries(masks_dilated[k], mode="outer")) > 0,
            128,
            (image_log / 2).astype(np.uint8),
        ).astype(np.uint8)
        image_rings = (image_log / 2).astype(np.uint8)
        for center in rings_coordinates[k]:
            center_y, center_x, radius = center
            circy, circx = ski.draw.disk(
                (center_y, center_x), radius, shape=image_rings.shape
            )
            image_rings[circy, circx] = 170
        image_outline = np.stack(
            (image_outline_dilated, image_outline, image_rings), axis=2
        )
        pil.Image.fromarray(image_outline).save(
            os.path.join(
                directory, "{:02}_OUTLINE.png".format(metadata[k]["ImageNumber"])
            )
        )
    return None


# create and save summary plots of the parameters for the detected fluorescent
# objects
# objects: dataframe for the parameters of fluorescent objects
# directory: path to which the plots will be saved
# returns nothing
def plot_data_summary(objects, directory):
    objects = pd.DataFrame(objects)
    objects["image_number"] = pd.to_numeric(
        objects["image_number"], downcast="integer", errors="coerce"
    ).astype("category")
    fig, axes = plt.subplots(3, 4)
    fig.set_figheight(20)
    fig.set_figwidth(30)
    fig.suptitle(objects["experiment"][0])
    sns.stripplot(
        objects,
        x="image_number",
        y="area",
        alpha=0.5,
        ax=axes[0, 0],
        hue="flag_ring",
        log_scale=True,
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="axis_major_length",
        alpha=0.5,
        ax=axes[0, 1],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="axis_minor_length",
        alpha=0.5,
        ax=axes[0, 2],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="volume_approx",
        alpha=0.5,
        ax=axes[0, 3],
        hue="flag_ring",
        log_scale=True,
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="intensity_max",
        alpha=0.5,
        ax=axes[1, 0],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="intensity_mean",
        alpha=0.5,
        ax=axes[1, 1],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="intensity_total",
        alpha=0.5,
        ax=axes[1, 2],
        hue="flag_ring",
        log_scale=True,
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="intensity_cv",
        alpha=0.5,
        ax=axes[1, 3],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="eccentricity",
        alpha=0.5,
        ax=axes[2, 0],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="solidity",
        alpha=0.5,
        ax=axes[2, 1],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="orientation",
        alpha=0.5,
        ax=axes[2, 2],
        hue="flag_ring",
    )
    sns.stripplot(
        objects,
        x="image_number",
        y="mean_distance_5_neighbors",
        alpha=0.5,
        ax=axes[2, 3],
        hue="flag_ring",
    )
    for ax in axes.reshape(-1):
        ax.set_xticks(range(1, 11))
    plt.close(fig)
    fig.savefig(
        os.path.join(directory, objects["experiment"][0] + "_objects_properties.png")
    )
    fig = sns.pairplot(
        objects,
        vars=[
            "equivalent_diameter_area",
            "axis_major_length",
            "eccentricity",
            "intensity_mean",
            "intensity_total",
            "intensity_cv",
            "solidity",
            "orientation",
            "mean_distance_5_neighbors",
        ],
        hue="flag_ring",
        diag_kind="kde",
    )
    fig.savefig(
        os.path.join(
            directory, objects["experiment"][0] + "_objects_properties_pairs.png"
        )
    )
    return None


# create and save summary plots of the parameters for each image
# metadata: metadata for the images
# directory: path to which the plots will be saved
# returns nothing
def plot_image_properties_summary(metadata, directory):
    data = pd.DataFrame(metadata)
    fig, axes = plt.subplots(4, 4)
    fig.set_figheight(25)
    fig.set_figwidth(25)
    fig.suptitle(metadata[0]["Experiment"])
    sns.scatterplot(
        data, x="ImageNumber", y="Entropy", ax=axes[0, 0], hue="Outlier", alpha=0.5
    )
    sns.scatterplot(
        data, x="ImageNumber", y="Blur", ax=axes[0, 1], hue="Outlier", alpha=0.5
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="objects_detected",
        ax=axes[0, 2],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="Counted cell number",
        ax=axes[0, 3],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="low_pass_mean",
        ax=axes[1, 0],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data, x="ImageNumber", y="low_pass_std", ax=axes[1, 1], hue="Outlier", alpha=0.5
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="low_pass_skew",
        ax=axes[1, 2],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="low_pass_kurtosis",
        ax=axes[1, 3],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="high_pass_mean",
        ax=axes[2, 0],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="high_pass_std",
        ax=axes[2, 1],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="high_pass_skew",
        ax=axes[2, 2],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="high_pass_kurtosis",
        ax=axes[2, 3],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="band_pass_mean",
        ax=axes[3, 0],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="band_pass_std",
        ax=axes[3, 1],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="band_pass_skew",
        ax=axes[3, 2],
        hue="Outlier",
        alpha=0.5,
    )
    sns.scatterplot(
        data,
        x="ImageNumber",
        y="band_pass_kurtosis",
        ax=axes[3, 3],
        hue="Outlier",
        alpha=0.5,
    )
    for ax in axes.reshape(-1):
        ax.set_xticks(range(1, 11))
    plt.close(fig)
    fig.savefig(
        os.path.join(directory, metadata[0]["Experiment"] + "_image_properties.png")
    )
    return None


# this function is the main sequence for the analysis of the images from one experiment
# 1. read the experiment metadata and detection data provided by Logos Biosystems
# 2. read all the fluorescence images
# 3. apply a bandpass filter to all image to remove low and high frequency noise
# 4. calculate an optimal threshold to detect fluorescent signal and create masks
# 5. clean, adjust and dilate masks
# 6. calculate various properties for each fluorescent object
# 7. detect rings from out of focus objects and flag overlapping objects
# 8. detect saturated pixels and flag overexposed objects
# 9. save dataframe in a .csv file
# 10. save summary plots for diagnosing potential issues
def full_analysis(directory):
    file_name = os.path.split(directory)[1]
    data_directory = (
        directory + "_DatInsights_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    metadata_directory, data_logos_detection, _ = read_logos_metadata(
        os.path.join(directory, file_name + ".csv")
    )

    assert metadata_directory["Name"] == file_name, (
        "The directory name '"
        + file_name
        + "' does not match the experiment name '"
        + metadata_directory["Name"]
        + "' in the metadata file."
    )

    print("Processing images in: " + directory)
    images, metadata = read_images(directory, "_RAW.tif")
    # print('Filtering RAW images with bandpass to flatten the background.')
    images_bandpass, metadata = zip(
        *[filter_bandpass(image, meta) for image, meta in zip(images, metadata)]
    )
    # print('Calculating the background intensity and detecting fluorescent signal.')
    masks, metadata, _ = threshold_background(images_bandpass, metadata)
    # print('Creating segmentation masks.')
    masks_cleaned = [mask_clean(mask) for mask in masks]
    # print('Adjusting mask relative to maximum intensity.')
    masks_adjusted, masks_dilated = zip(
        *[
            mask_mid_intensity(mask, image)
            for mask, image in zip(masks_cleaned, images_bandpass)
        ]
    )
    # print('Detecting out of focus rings.')
    label_rings, rings_coordinates = detect_oof_rings(images_bandpass, masks_adjusted)
    # print('Calculating objects properties.')
    data_objects, metadata = extract_region_properties(
        masks_adjusted,
        masks_dilated,
        images_bandpass,
        metadata,
        data_logos_detection,
        metadata_directory,
    )
    # print('Flag out of focus objects.')
    data_objects = flag_oof_rings(data_objects, label_rings, metadata)
    # print('Flag saturated objects intensity.')
    data_objects = flag_saturated_intensity(
        data_objects, images, masks_adjusted, metadata
    )
    # print('Flag objects touching the border.')
    data_objects = flag_border(data_objects, masks_adjusted, metadata)
    print("Write data in: " + os.path.join(data_directory, file_name + "_data.csv"))
    if not (os.path.exists(data_directory)):
        os.makedirs(data_directory)
    pd.DataFrame(data_objects).to_csv(
        os.path.join(data_directory, file_name + "_data.csv"),
        index_label="index",
    )
    pd.DataFrame(metadata).to_csv(
        os.path.join(data_directory, file_name + "_metadata.csv"),
        index_label="index",
    )
    # print('Writing images and masks.')
    save_processed_images(
        metadata,
        images_bandpass,
        masks_adjusted,
        masks_dilated,
        rings_coordinates,
        data_directory,
    )
    # print('Plot summaries.')
    plot_data_summary(data_objects, data_directory)
    plot_image_properties_summary(metadata, data_directory)
    # print()
    return None
