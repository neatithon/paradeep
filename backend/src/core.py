"""
ParaDeep Core Module
BiLSTM-CNN model for paratope prediction
Exact implementation matching the original ParaDeep repository
"""
import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from pathlib import Path

# -----------------------------
# Constants (matching original)
# -----------------------------
MAX_SEQ_LEN = 130
EMBED_DIM = 21
HIDDEN_DIM = 64

# Amino acid mapping - MUST be alphabetical order to match original
AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"
AA_TO_IDX = {aa: idx for idx, aa in enumerate(AMINO_ACIDS)}
AA_TO_IDX["X"] = len(AA_TO_IDX)  # unknown AA = 20


class MultiKernelBiLSTM_Embedding(nn.Module):
    """H-chain model with learned embeddings"""
    def __init__(self, vocab_size, emb_dim, hidden_dim, conv_kernel_size, seq_len=130):
        super().__init__()

        if conv_kernel_size == 'Full':
            conv_kernel_size = seq_len

        self.embedding = nn.Embedding(vocab_size, emb_dim, padding_idx=0)
        self.bilstm = nn.LSTM(emb_dim, hidden_dim, batch_first=True, bidirectional=True)
        self.conv = nn.Conv1d(hidden_dim * 2, hidden_dim, conv_kernel_size, padding=conv_kernel_size // 2)
        self.fc = nn.Linear(hidden_dim, 1)

    def forward(self, x):
        x = self.embedding(x)
        x, _ = self.bilstm(x)
        x = x.transpose(1, 2)
        x = F.relu(self.conv(x)).transpose(1, 2)
        return torch.sigmoid(self.fc(x)).squeeze(-1)


class MultiKernelBiLSTM_OneHot(nn.Module):
    """L-chain model with one-hot encoding"""
    def __init__(self, input_dim, hidden_dim, conv_kernel_size, seq_len=130):
        super().__init__()

        if conv_kernel_size == 'Full':
            conv_kernel_size = seq_len

        self.bilstm = nn.LSTM(input_dim, hidden_dim, batch_first=True, bidirectional=True)
        self.conv = nn.Conv1d(hidden_dim * 2, hidden_dim, conv_kernel_size, padding=conv_kernel_size // 2)
        self.fc = nn.Linear(hidden_dim, 1)

    def forward(self, x):
        x, _ = self.bilstm(x)
        x = x.transpose(1, 2)
        x = F.relu(self.conv(x)).transpose(1, 2)
        return torch.sigmoid(self.fc(x)).squeeze(-1)


def truncate_or_pad(seq: str) -> str:
    """Truncate or pad sequence to MAX_SEQ_LEN"""
    if len(seq) > MAX_SEQ_LEN:
        return seq[:MAX_SEQ_LEN]
    return seq + "X" * (MAX_SEQ_LEN - len(seq))


def one_hot_encode(seq: str) -> torch.Tensor:
    """One-hot encode a sequence for L-chain model"""
    vecs = []
    for aa in seq:
        vec = [0] * len(AA_TO_IDX)
        idx = AA_TO_IDX.get(aa, AA_TO_IDX["X"])
        vec[idx] = 1
        vecs.append(vec)
    return torch.tensor(vecs, dtype=torch.float32)


def encode_sequence(seq: str) -> torch.Tensor:
    """Index encode a sequence for H-chain model"""
    idxs = [AA_TO_IDX.get(aa, AA_TO_IDX["X"]) for aa in seq]
    return torch.tensor(idxs, dtype=torch.long)


class ParaDeepPredictor:
    """Paratope prediction using pre-trained BiLSTM-CNN models"""
    
    def __init__(self, model_h_path: str, model_l_path: str):
        self.device = torch.device('cpu')
        
        # Load H-chain model (uses embedding)
        print(f"Loading H-chain model: {model_h_path}")
        self.model_h = MultiKernelBiLSTM_Embedding(
            vocab_size=21,
            emb_dim=EMBED_DIM,
            hidden_dim=HIDDEN_DIM,
            conv_kernel_size='Full',
            seq_len=MAX_SEQ_LEN
        )
        self.model_h.load_state_dict(torch.load(model_h_path, map_location=self.device, weights_only=False))
        self.model_h.to(self.device)
        self.model_h.eval()
        
        # Load L-chain model (uses one-hot)
        print(f"Loading L-chain model: {model_l_path}")
        self.model_l = MultiKernelBiLSTM_OneHot(
            input_dim=len(AA_TO_IDX),  # 21
            hidden_dim=HIDDEN_DIM,
            conv_kernel_size='Full',
            seq_len=MAX_SEQ_LEN
        )
        self.model_l.load_state_dict(torch.load(model_l_path, map_location=self.device, weights_only=False))
        self.model_l.to(self.device)
        self.model_l.eval()
    
    def predict(self, sequence: str, chain_type: str = 'H') -> dict:
        """
        Predict paratope residues for a single sequence.
        
        Args:
            sequence: Amino acid sequence string
            chain_type: 'H' for heavy chain, 'L' for light chain
            
        Returns:
            dict with sequence, predictions, and scores
        """
        sequence = sequence.upper().strip()
        
        # Remove any invalid characters
        valid_aas = set(AA_TO_IDX.keys())
        sequence = ''.join([aa if aa in valid_aas else 'X' for aa in sequence])
        
        if len(sequence) == 0:
            return {
                'sequence': '',
                'chain_type': chain_type,
                'residues': [],
                'paratope_count': 0,
                'total_residues': 0,
                'error': 'Empty sequence'
            }
        
        # Store original length before padding
        original_len = min(len(sequence), MAX_SEQ_LEN)
        
        # Pad/truncate sequence
        seq_padded = truncate_or_pad(sequence)
        
        # Select model and encode based on chain type
        is_heavy = chain_type.upper() == 'H'
        
        if is_heavy:
            model = self.model_h
            x = encode_sequence(seq_padded).unsqueeze(0).to(self.device)
        else:
            model = self.model_l
            x = one_hot_encode(seq_padded).unsqueeze(0).to(self.device)
        
        # Predict
        with torch.no_grad():
            probs = model(x).squeeze(0).cpu().numpy()
        
        # Only use predictions for original sequence length (not padding)
        probs = probs[:original_len]
        preds = (probs >= 0.5).astype(int)
        
        # Build per-residue results
        residues = []
        for i in range(original_len):
            residues.append({
                'position': i + 1,  # 1-indexed
                'amino_acid': sequence[i],
                'score': float(round(probs[i], 4)),
                'is_paratope': bool(preds[i])
            })
        
        return {
            'sequence': sequence[:original_len],
            'chain_type': chain_type,
            'residues': residues,
            'paratope_count': int(sum(preds)),
            'total_residues': original_len
        }
    
    def predict_batch(self, sequences: list) -> list:
        """
        Predict paratopes for multiple sequences.
        
        Args:
            sequences: List of dicts with 'sequence' and 'chain_type' keys
            
        Returns:
            List of prediction results
        """
        results = []
        for item in sequences:
            seq = item.get('sequence', '')
            chain = item.get('chain_type', 'H')
            result = self.predict(seq, chain)
            results.append(result)
        return results


# Global predictor instance (lazy loaded)
_predictor = None

def get_predictor() -> ParaDeepPredictor:
    """Get or create the global predictor instance"""
    global _predictor
    if _predictor is None:
        models_dir = Path(__file__).parent.parent / 'models'
        model_h = models_dir / 'Best_Model_H.pt'
        model_l = models_dir / 'Best_Model_L.pt'
        _predictor = ParaDeepPredictor(str(model_h), str(model_l))
    return _predictor


def predict_paradeep(input_path, model_H_path, model_L_path, 
                     kernel_H='Full', kernel_L='Full',
                     output_path=None, visualize=True, plot_dir=None):
    """
    Legacy function for CLI compatibility.
    Reads sequences from file and writes predictions to CSV.
    """
    import pandas as pd
    
    predictor = ParaDeepPredictor(model_H_path, model_L_path)
    
    # Read input file
    if input_path.endswith('.csv'):
        df = pd.read_csv(input_path)
        sequences = df.to_dict('records')
    elif input_path.endswith('.fasta'):
        sequences = []
        with open(input_path, 'r') as f:
            current_id = None
            current_seq = []
            for line in f:
                line = line.strip()
                if line.startswith('>'):
                    if current_id:
                        sequences.append({
                            'id': current_id,
                            'sequence': ''.join(current_seq),
                            'chain_type': 'H' if 'heavy' in current_id.lower() else 'L'
                        })
                    current_id = line[1:]
                    current_seq = []
                else:
                    current_seq.append(line)
            if current_id:
                sequences.append({
                    'id': current_id,
                    'sequence': ''.join(current_seq),
                    'chain_type': 'H' if 'heavy' in current_id.lower() else 'L'
                })
    else:
        sequences = []
        with open(input_path, 'r') as f:
            for i, line in enumerate(f):
                line = line.strip()
                if line:
                    sequences.append({
                        'id': f'seq_{i+1}',
                        'sequence': line,
                        'chain_type': 'H'
                    })
    
    # Predict
    results = []
    for seq_data in sequences:
        result = predictor.predict(seq_data['sequence'], seq_data.get('chain_type', 'H'))
        result['id'] = seq_data.get('id', '')
        results.append(result)
    
    # Output
    if output_path:
        rows = []
        for r in results:
            for res in r['residues']:
                rows.append({
                    'id': r['id'],
                    'chain_type': r['chain_type'],
                    'position': res['position'],
                    'amino_acid': res['amino_acid'],
                    'score': res['score'],
                    'is_paratope': res['is_paratope']
                })
        pd.DataFrame(rows).to_csv(output_path, index=False)
    
    return results
