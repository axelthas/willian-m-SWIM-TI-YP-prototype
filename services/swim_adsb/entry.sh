#!/bin/bash

env_update /app/swim_adsb/_config.yml /app/swim_adsb/config.yml && \

python3 /app/swim_adsb/app.py
