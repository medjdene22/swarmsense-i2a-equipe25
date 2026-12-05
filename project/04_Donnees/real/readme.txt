Readme for BeeObserver Inspection Data
-------------------------------

The inspection data was collected using the web app described in the paper. Additionally, this directory contains information used for the preprocessing.

all_info.csv: overview, which time period were used for each colony. Uncalibrated data was removed

categories: list of categories used in dropdown menus of the app. corresponds with category_id in inspections.csv

inspections.csv: inspection information collected by beekeepers using the webapp. see details below

locations.csv: location of hives. key is a unique identifier for each sensor kit

 ------ inspection data
 
 ----columns
 "inspection_id": unique indentifier of inspection
 "created_at": date when inspection was performed
 "deleted_at": date, when, if at all, inspection information was deleted
 "impression": overall impression of the colony (format: Smileys (3): 1 = sad smiley, 2 = neutral smiley, 3 = happy smiley)
 "attention": boolean, specifying if colony need attention
 "category_id": id of inspection category
 "value": selected value
 "category_type": type of category, see below
 "hive_type": hive type
 "translation": name of inspection category
 "hive_id": id of hive/ honey bee colony
 "key": key of sensor setup
 "coordinate_lat": latitude of hive location
 "coordinate_lon": longitude of hive location
 
 
 type of inspection data:
 
Number positive: Positive number, e.g. count of frames
Boolean: 0 = false, 1 = true
Smileys (3): 1 = sad smiley, 2 = neutral smiley, 3 = happy smiley
Number percentage: number between 0 and 100
Number X decimals: number with up to X decimals
Dropdown list: a catergory with unique identifier. see categories.csv
Score (0-5): 0 = little/small and 5 = large


