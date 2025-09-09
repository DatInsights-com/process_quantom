# Data output documentation

The analsyis of the images produces a **[name of experiment]_data.csv** file containing the following parameters extracted for each object.

## Morphology

**area**\
Area of the detected object in $\mu m^2$ (number of pixels x pixel area). The boundary of an object is defined by the pixels that have an intensity more or equal to the maximum intensity.

**axis_major_length**\
Length in $\mu m$ of the major axis of the ellipse that has the same normalized second central moments as the object. A single pixel has zero length.

**axis_minor_length**\
Length in $\mu m$ of the minor axis of the ellipse that has the same normalized second central moments as the object. A single pixel has zero length.

**eccentricity**\
Eccentricity of the ellipse that has the same second moments as the object. The eccentricity is the ratio of the distance between the foci of the ellipse and its major axis length. The value is between 0 and 1. 0 corresponds to a circle, 1 to a straight segment.

**equivalent_diameter_area**\
Diameter in $\mu m$ of an hypothetical circle with the same area as the object.

**solidity**\
Proportion of the pixels in the convex hull that are also in the objecy. The solidity is calculated as actual area / area of the convex hull. Between 0 and 1.

**perimeter**\
Distance in $\mu m$ around the boundary of the object.

**num_pixels**\
Total number of pixels covered by the object.

**euler_number**\
For a single object, the Euler number is 1 minus the number of holes in the object.

**volume_approx**\
The volume in $\mu m^3$ of the object is calculated assuming that its shape is a pefect cylinder with a half-sphere at the each extremity. Therefore, the calculation is only an approximation that will be innacurate for objects with more complex shapes. The calculation is: ((axis_major_length - axis_minor_length)
            *((axis_minor_length + 1) / 2)$^2$
            * $\pi$) + (4 / 3 * $\pi$ ((axis_minor_length + 1) / 2)$^3$). One is added to axis_minor_length to compensate for the fact that single pixel have axis length zero.

## Fluorescence signal

**intensity_max**\
Value of the pixel with the greatest intensity in the object minus the average intensity of the background.

**intensity_mean**\
Average of the values of all the pixels in the object minus the average intensity of the background.

**intensity_min**\
Value of the pixel with the lowest intensity in the object minus the average intensity of the background.

**intensity_std**\
Standard deviation of the values of the pixels (minus background) in the object.

**intensity_total**\
Sum of the values of all the pixels (minus background) in the object including the surrounding area to capture signal spread.

**intensity_cv**\
Coefficient of variation of the values of the pixels in the object (intensity_std / intensity_mean).

## Position

**centroid_weighted-0**\
X coordinate in pixel of the center of mass of the object relative to the image.

**centroid_weighted-1**\
Y coordinate in pixel of the center of mass of the object relative to the image.

**orientation**\
Angle between the x-axis and the major axis of the ellipse that has the same second-moments as the object. The value is in degrees, ranging from -90 degrees to 90 degrees.

**mean_distance_5_neighbors**\
The average distance in $\mu m$ of the 5 closet neighbors of the object. NA if there are less than 5 neighbors.

## Flags

**flag_image**\
TRUE if the image containing the object has been flagged as an outlier. Examination of the image is recommended to identify artifacts.

**flag_ring**\
TRUE if the object overlaps with a detected out of focus object. Examination of the object is recommended.

**flag_saturated**\
TRUE is at least the values of two pixels are saturated. The calculations of the intensity statistics may be innacurate.

**flag_border**\
TRUE if the object overlaps with the border of the image. The object may be truncated and the calculations of morphology and intensity may be innacurate.

## Metadata

**label**\
Unique arbritrary identifier of the object in an image.

**image_number**\
Number of the corresponding image in the experimental series.

**experiment**\
Name of the experiment.

**date_time**\
Date and time at which the experiment was recorded.

**LED level**\
Level of the LED light exposure set in the QUANTOM reader.

## LOGOS analysis

**logos_index**\
Unique arbritrary identifier of the object in an image.

**logos_x**\
X coordinate in pixel of the center of mass of the object relative to the image.

**logos_y**\
Y coordinate in pixel of the center of mass of the object relative to the image.

**logos_size**\
Area of the detected object in $\mu m^2$ (number of pixels x pixel area).

**logos_roundness**\
It is likely calculated as 1 minus eccentricity.
