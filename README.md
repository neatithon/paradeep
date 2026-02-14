# ParaDeep

Deep learning based antibody paratope prediction.

## Overview
## Overview
Predicts paratope regions on antibody sequences using a BiLSTM-CNN deep learning architecture.

## Features
- **Interactive Visualization**: Highlight paratope residues on antibody sequences.
- **Batch Processing**: Analyze multiple sequences simultaneously.
- **Prediction History**: Store and retrieve past analyses.
- **Export Options**: Download results as CSV.
- **Scientific Theme**: Designed with a medical/research aesthetic.

## Architecture

### Backend (FastAPI + PyTorch)
- Paratope prediction service using BiLSTM-CNN models (`Best_Model_H.pt`, `Best_Model_L.pt`).
- Endpoints for single/batch prediction, sample retrieval, and history management.
- MongoDB integration for persistence.

### Frontend (React)
- Modern UI built with Shadcn UI components.
- Real-time sequence input and visualization.
- Sample data for quick testing (Trastuzumab, Rituximab, etc.).

## Getting Started

### Backend
1. Navigate to the `backend` directory.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the server:
   ```bash
   uvicorn server:app --reload --host 0.0.0.0 --port 8000
   ```

### Frontend
1. Navigate to the `frontend` directory.
2. Install dependencies:
   ```bash
   npm install
   ```
3. Start the application:
   ```bash
   npm start
   ```
