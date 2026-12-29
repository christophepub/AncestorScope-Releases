#!/bin/sh
cd "$(dirname "$0")" && python3 disque.py
printf "\nAppuyez sur Entrée pour fermer / Press Enter to close. "; read x
