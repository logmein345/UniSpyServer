# UniSpyServer

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white) ![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white) ![WebSockets](https://img.shields.io/badge/WebSockets-334155?style=flat-square) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

This repository is a customized fork of [GameProgressive/UniSpyServer](https://github.com/GameProgressive/UniSpyServer), a Python implementation of legacy GameSpy multiplayer services. Credit for the original project belongs to its upstream developers.

The fork contains changes maintained for SpyNode Network. Service implementation and automated tests do not establish compatibility with every game or platform.

## Technology stack

Python and FastAPI provide the application and backend API; SQLAlchemy and PostgreSQL support persistent data, Redis supports caching and messaging, and WebSockets support internal communication. Docker supports containerized deployment. Python dependencies are listed in [src/requirements.txt](src/requirements.txt).

See the [pull requests](https://github.com/logmein345/UniSpyServer/pulls?q=is%3Apr) for fork-specific changes and their validation status.
