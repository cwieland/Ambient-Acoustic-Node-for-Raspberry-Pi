#!/bin/bash
# Upgrade all components
sudo apt update
sudo apt upgrade -y

# Install necessary libraries
#sudo apt install python3-venv -y
sudo apt install libportaudio2 portaudio19-dev -y

# Configure python
python3 -m venv env
source env/bin/activate
pip install numpy sounddevice shazamio

# Setup script as a service
sudo cp now_playing_service.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable now_playing_service.service
sudo systemctl start now_playing_service.service