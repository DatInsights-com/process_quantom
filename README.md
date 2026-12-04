# Process Quantom

Python image-processing pipeline for fluorescence images produced by the Logos Biosystems QUANTOM Tx Microbial Cell Counter.

The pipeline reads an experiment directory, applies background and noise filtering, segments fluorescent objects, extracts morphology and fluorescence measurements, flags out-of-focus rings, saturated pixels, and border objects, and writes tabular results and diagnostic images.

## Repository layout

- `start_analysis.py` - Docker entry point; discovers valid experiment directories and processes them in parallel.
- `datinsights/functions.py` - image filtering, segmentation, object-property extraction, quality flags, and output generation.
- `datinsights/__init__.py` - public Python package exports.
- `demo_image_processing.ipynb` - interactive, step-by-step walkthrough of the analysis.
- `documentation/OUTPUTS.md` - description of the object-level output fields.
- `test_data/rsg-led-5/` - example dataset containing RAW TIFF files and QUANTOM metadata.
- `Dockerfile` and `docker-compose.yml` - containerized execution setup.
- `requirements.txt` - Python runtime dependencies.
- `environment.yml` - optional Micromamba/Conda development environment.
- `.tests/test.Rmd` - exploratory R analysis of generated `_data.csv` files.

## Input format

Place each experiment in its own directory below `data/`. An experiment directory must contain:

- `_RAW.tif` fluorescence images, for example `01_RAW.tif`
- A metadata CSV named exactly like the directory, for example `rsg-led-5/rsg-led-5.csv`

The directory name must match the `Name` field in the metadata CSV. The CSV must include the QUANTOM metadata and LOGOS detection table expected by `read_logos_metadata()`:

- a `#image` table describing detected objects
- a `#field` table describing focus fields

The example `test_data/rsg-led-5/` directory demonstrates this layout. `_TAG.tif` files and PDFs in the example are not used by the Python pipeline.

Invalid directories are reported when they are missing `_RAW.tif` images or a matching metadata CSV.

## Run with Docker

1. Install Docker with Docker Compose.
2. Copy experiment directories into `data/`.
3. From the repository root, build and run:

```bash
docker compose up --build
```

The container mounts `./data` as `/data` and runs:

```bash
python ./start_analysis.py /data _RAW.tif
```

The default CPU worker count is half of the available CPUs, rounded up. Filesystem and container permissions should allow the container to create output directories in `data/`.

## Run locally

Python 3.12 is used by the Docker image. Install the Python dependencies in a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python start_analysis.py /absolute/path/to/data _RAW.tif
```

To process only the included sample:

```bash
python start_analysis.py test_data _RAW.tif
```

The main script can also be run through the `demo_image_processing.ipynb` notebook for interactive inspection of each processing stage.

## Output

For an experiment directory named `experiment-name`, processing creates a sibling directory:

```text
data/experiment-name_DatInsights_<YYYYMMDD_HHMMSS>/
```

The timestamp is generated separately for each processed experiment. Each output directory contains:

| Output | Description |
| --- | --- |
| `<experiment>_data.csv` | Object-level morphology, fluorescence, position, LOGOS metadata, and quality flags |
| `<experiment>_metadata.csv` | Per-image TIFF metadata and image-quality statistics |
| `<experiment>_objects_properties.png` | Object-property plots grouped by image and ring flag |
| `<experiment>_objects_properties_pairs.png` | Pairwise object-property plots |
| `<experiment>_image_properties.png` | Per-image entropy, blur, object count, and filter statistics |
| `##_LOG.png` | Log-scaled filtered image |
| `##_MASK.png` | Adjusted segmentation mask |
| `##_OUTLINE.png` | RGB diagnostic showing dilation, object boundaries, and detected rings |

Field definitions are documented in [documentation/OUTPUTS.md](documentation/OUTPUTS.md).

## Development

The repository is based on a Python package named `datinsights`. It exports image discovery, TIFF and metadata readers, filtering and segmentation functions, object-property extraction, quality checks, plotting, and `full_analysis()`.

The optional `environment.yml` provides Jupyter and test tooling through Micromamba/Conda. The R notebook under `.tests/test.Rmd` demonstrates downstream statistical modeling and expects `_data.csv` files under a `data/` directory.
