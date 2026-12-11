import json
import pandas as pd

path = "../data/raw/nasa_power_2026_10.json"
with open(path, encoding="utf-8") as f:
    data = json.load(f)
    
p = data["properties"]["parameter"]          

missing = data["header"]["fill_value"]

rows = []
for date in p["T2M"]:                        
    def clean(value):
        
        return None if value == missing else value

    temp  = clean(p["T2M"][date])
    rain  = clean(p["PRECTOTCORR"][date])
    sun   = clean(p["ALLSKY_SFC_SW_DWN"][date])   # NASA gives MJ/m²/day

    rows.append({
        "observation_date": f"{date[:4]}-{date[4:6]}-{date[6:]}",   # 20261001 -> 2026-10-01
        "temp_c": temp,
        "precip_mm": rain,
        "solar_mj_m2": sun,
        "solar_kwh_m2": round(sun / 3.6, 3) if sun is not None else None,  # 1 kWh = 3.6 MJ
        "source": "NASA POWER",
    })
    

df = pd.DataFrame(rows)
print(df.head())
print(df.shape)                              # should be (31, 6)
print("Average temp:", round(df["temp_c"].mean(), 1), "°C")
print("Total rain:", round(df["precip_mm"].sum(), 1), "mm")

df.to_csv("../data/processed/climate_observation_jas.csv", index=False)
print("Saved!")