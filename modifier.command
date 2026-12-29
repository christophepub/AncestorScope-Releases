#!/bin/sh
cd "$(dirname "$0")" && python3 compagnon.py
printf "\nAppuyez sur Entrée pour fermer / Press Enter to close. "; read x
