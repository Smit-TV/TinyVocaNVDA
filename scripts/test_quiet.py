"""test_quiet.py <stage> [plain]: loads and runs a model for 12 s; watch its connections with ss. plain: ONNX Runtime without the add-on."""
import sys,time
S=sys.argv[1]
if len(sys.argv)>2:
    sys.path[:0]=[S+"/lib",S+"/lib/windows"] if sys.platform=="win32" else [S+"/lib"]; import onnxruntime as o
else:
    sys.path.insert(0,S+"/synthDrivers"); from _tinyVocaFast import engine; o=engine.ort
import numpy as np
s=o.InferenceSession(S+"/lib/onnxruntime/datasets/mul_1.onnx",providers=["CPUExecutionProvider"]); i=s.get_inputs()[0]; s.run(None,{i.name:np.zeros(i.shape,np.float32)}); time.sleep(12); print("ran")
