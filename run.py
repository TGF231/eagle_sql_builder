"""Ponto de entrada: python run.py"""
import sys

from app import create_app


def main():
    qapp, win = create_app()
    win.show()
    sys.exit(qapp.exec())


if __name__ == "__main__":
    main()
