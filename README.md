# Lightning-Fast Limit Order Book (C++)

A modern C++ implementation of a **low-latency matching engine** and **limit order book** with support for market/limit/stop/stop-limit orders, an order‑replay pipeline, and a Python analytics suite for end‑to‑end latency exploration at scale.

> On commodity hardware the original benchmark reached **~480K orders/second** with nanosecond‑level timing (your numbers will vary by CPU, compiler, and flags).

---

## Table of Contents

- [Why](#why)
- [Features](#features)
- [Architecture Overview](#architecture-overview)
- [Repository Layout](#repository-layout)
- [Build](#build)
- [Workload Generation](#workload-generation)
- [Replay & CSV Output](#replay--csv-output)
- [Visualization](#visualization)
- [Key Findings (What to Watch)](#key-findings-what-to-watch)
- [Reproducibility](#reproducibility)
- [License](#license)

---

## Why

Matching engines are throughput bottlenecks: requests arrive concurrently, but **matching is logically sequential**. That makes data‑structure choices and constant‑factor optimizations decisive. This project demonstrates an approach that combines:

- **O(1)** access to the inside market (best bid/ask) with maintained **edge pointers**.
- **O(log M)** price‑level maintenance via balanced trees (AVL).
- **O(1)** queue operations within a price level (FIFO fairness).

> In the complexity statements above, **M** = number of *active* price levels.

---

## Features

- **Order types**
  - Market
  - Limit: add / modify / cancel
  - Stop: add / modify / cancel
  - Stop‑Limit: add / modify / cancel
- **Fairness**: price‑time priority (FIFO within each price level).
- **Data structures**
  - Two AVL trees for bid/ask **limit** price levels.
  - Two AVL trees for **stop**/**stop‑limit** triggers (keyed by stop price).
  - Pointers to **highestBuy** and **lowestSell** for O(1) access to the inside market.
  - Hash maps for order lookup by ID and for reusing price‑level nodes.
- **I/O pipeline**
  - Text order stream → C++ pipeline → CSV with per‑order latency, trades executed, and AVL rotations.
- **Analytics**
  - Python visualizations (histogram, density, robustness over time, per‑trade normalization, etc.).

---

## Architecture Overview

### Core types

- **`Order`**  
  Doubly‑linked nodes in a price‑level queue; tracked by ID via a hash map. Supports partial fill, cancel, and modify (O(1) splices). Each order references its parent `Limit` node for volume accounting.

- **`Limit`** (price level)  
  Holds queue head/tail, order count, total volume, and AVL tree links. Appends are O(1); when a level becomes empty it is removed from the tree and may trigger rebalancing.

- **`Book`**  
  - AVL trees for bids/asks with **edge pointers** to the best price levels.
  - Separate AVL trees for stop/stop‑limit orders keyed by stop price.
  - Hash maps for order lookup and price‑level reuse.
  - Counters exposed for analytics (e.g., executed trades during a call, number of AVL rotations).

### Intended complexities

- First order at a **new** price level: **O(log M)** (tree insertion and potential rotation)  
- Add subsequent orders at an **existing** price: **O(1)** (queue append)  
- Cancel / modify an order: **O(1)** (plus price‑level deletion + rebalance if emptied)  
- Get best bid/ask, volume at best: **O(1)** (edge pointers)

### Assumptions

- Positive shares, positive prices, and globally unique order IDs.

---

## Repository Layout

```
Limit_Order_Book/      # Book, Limit, Order (engine)
Generate_Orders/       # Synthetic workload generator + initial seed
Process_Orders/        # Order replay pipeline + plotting scripts
test/                  # GoogleTest suites
figures/               # Original figures (if present)
figures_v2/            # New figures produced by the enhanced visualizer
main.cpp               # Entry point
CMakeLists.txt
```

---

## Build

### Prerequisites (macOS)

```bash
xcode-select --install          # clang toolchain
brew install cmake ninja python
python3 -m pip install --upgrade pip numpy pandas matplotlib
```

### Configure & compile (Release)

```bash
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
```

> **If you see** `add_subdirectory(googletest) ... not an existing directory`  
> Choose one:  
> 1) **Vendor** googletest into `./googletest` (submodule or tarball), **or**  
> 2) Switch to CMake **FetchContent** in your `CMakeLists.txt` to auto‑fetch gtest (recommended), **or**  
> 3) Temporarily comment out the testing block to just build the engine.

**Example (FetchContent)**

```cmake
option(LOB_BUILD_TESTS "Build unit tests" ON)
if(LOB_BUILD_TESTS)
  include(FetchContent)
  FetchContent_Declare(googletest
    GIT_REPOSITORY https://github.com/google/googletest.git
    GIT_TAG        v1.14.0
  )
  FetchContent_MakeAvailable(googletest)
  enable_testing()
  add_subdirectory(test)
endif()
```

---

## Workload Generation

The repository includes a generator under `Generate_Orders/` to produce a large request stream:

- Seed the book with ~**11k** initial orders centered around a reference price (e.g., 300).
- Generate **millions** of requests across order types with realistic distributions.

> The default executable (`LimitOrderBook`) expects two input files in the **current working directory**:  
> `./initialOrders.txt` and `./Orders.txt`.

### Creating `Orders.txt`

**Option A — Small helper executable (recommended)**  
Add a tiny driver (e.g., `tools/gen_orders.cpp`) that constructs `GenerateOrders`, calls:
- `createInitialOrders(init_count, price_center)` → write `./initialOrders.txt`
- `createOrders(N)` → write `./Orders.txt`

Then wire it up in CMake:

```cmake
add_executable(lob_make_orders tools/gen_orders.cpp)
target_link_libraries(lob_make_orders PRIVATE LimitOrderBook_lib)
```

Build & generate:

```bash
cmake --build build -j
./build/lob_make_orders      # writes ./initialOrders.txt and ./Orders.txt
```

**Option B — Generate inside `main.cpp` (temporary)**  
Call the generator at program start (then remove once the datasets are created).

> **Important:** If the generator uses absolute **Windows** paths, update them to **relative POSIX** paths (e.g., `./Orders.txt`) on macOS.

---

## Replay & CSV Output

Run the engine (from the repo root so relative paths resolve):

```bash
./build/LimitOrderBook
```

The `Process_Orders/OrderPipeline` records per‑order latency and writes:

```
order_processing_times.csv
```

**CSV Columns**

```
Order Type, Times(ns), Executed Orders(count), AVL Tree Balances(count)
```

- `Times` is nanoseconds per processed line.  
- `Executed Orders` counts fills done by that request (0 for most non‑trading ops).  
- `AVL Tree Balances` counts rotations done during structural updates on that request.

---

## Visualization

Use the enhanced analyzer (keeps original semantics, adds new perspectives and a new theme):

```bash
cd Process_Orders
python3 data_visualisation_plus.py
```

Figures are saved to `../figures_v2/`.  
Below are **placeholder** image links—replace the paths if your images live elsewhere (e.g., keep as `docs/img/...` and copy PNGs there).

### Order types distribution (all orders)

![Order Types pie chart](figures_v2/order_types_pie.png)
<!-- Replace with your actual path, e.g., figures_v2/latency_histogram.png -->

### Latency distribution (all orders)

![Latency histogram](figures_v2/latency_histogram.png)
<!-- Replace with your actual path, e.g., figures_v2/latency_histogram.png -->

### Latency vs. number of trades (density, hexbin)

![Latency vs trades — hexbin](figures_v2/latency_vs_trades_hexbin.png)
<!-- Replace with your actual path, e.g., figures_v2/latency_vs_trades_hexbin.png -->

### Mean latency by non-trading order type (15/85 percentile bars)

![Mean latency by non-trading type](figures_v2/mean_latency_nontrading.png)
<!-- Replace with your actual path, e.g., figures_v2/mean_latency_nontrading.png -->

### Running median over time (robust drift check)

![Running median of latency](figures_v2/latency_running_median.png)
<!-- Replace with your actual path, e.g., figures_v2/latency_running_median.png -->

### Latency per trade vs trades per order (normalization)

![Latency per trade vs trades per order](figures_v2/latency_per_trade.png)
<!-- Replace with your actual path, e.g., figures_v2/latency_per_trade.png -->


---

## Key Findings (What to Watch)

- **Trading intensity matters**: latency grows with the number of trades an order executes (deep crossing consumes many queued orders).
- **Structural costs exist**: AVL rotations (inserting/removing price levels) add microsecond‑scale spikes in some workloads.
- **Non‑trading ops should be tight**: add/modify/cancel latencies should have narrow percentile bands; regressions here often indicate queue or map hot paths.
- **Time stability**: the running‑median plot helps reveal warm‑up, thermal throttling, or data‑dependent drifts.

---

## Reproducibility

- **CPU pinning**: fix CPU frequency/governor and isolate cores to reduce jitter.
- **Deterministic inputs**: seed the generator’s RNG for repeatable order streams.
- **Constant parameters**: keep distribution parameters identical across runs when A/B testing.
- **Overlay comparisons**: compare compilers/flags by overlaying histograms and the hexbin plot.
- **Normalize**: use the per‑trade metric to separate fixed per‑order overhead from marginal matching cost.

