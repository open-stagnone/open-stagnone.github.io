@echo off
chcp 65001 >nul
title Open Stagnone
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 strumenti\avvia.py) else (python strumenti\avvia.py)
if errorlevel 1 (echo. & echo Per aprire il sito serve Python: https://www.python.org/downloads/ & pause)
