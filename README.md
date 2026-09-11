# alpha-inventory

> FIFO inventory engine with sub-4% variance guarantee. Built for kitchens that count every ounce.

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-009688.svg)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## What It Does

Tracks inventory batches from receipt to consumption using strict FIFO ordering. Every deduction is atomic, idempotent, and timestamped. Physical counts trigger automatic variance calculation. If variance exceeds 4%, the system flags it.

Designed for food service environments where shrinkage (theft, spoilage, waste) eats margins silently.

## Quick Start

```bash
git clone https://github.com/your-username/alpha-inventory.git
cd alpha-inventory
chmod +x install.sh
./install.sh
./scripts/dev_server.sh
