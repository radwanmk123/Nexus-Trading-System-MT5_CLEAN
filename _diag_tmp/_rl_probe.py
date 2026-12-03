import pickle, json, io

p = r"D:\Nexus-Trading-System-MT5_CLEAN\models_store\traders\rl_ppo.pkl"

class Tolerant(pickle.Unpickler):
    def find_class(self, module, name):
        if module.startswith("torch"):
            import torch.nn as nn
            mod = __import__("torch.nn", fromlist=["x"])
            obj = getattr(mod, name, None) if not name.startswith("_") else None
            if obj is None:
                obj = type(name, (object,), {})
            return obj
        if module == "services" or module.startswith("services"):
            return type("Fake", (object,), {"__getattr__": lambda self, k: None})
        return super().find_class(module, name)

with open(p, "rb") as f:
    data = f.read()

u = Tolerant(io.BytesIO(data))
st = u.load()

def desc(v):
    try:
        import numpy as np
        return f"ndarray shape={v.shape} dtype={v.dtype}"
    except Exception:
        return type(v)

for k, v in st.items():
    if k == "model_state_dict":
        print(k, type(v))
    elif k == "performance":
        print(k, v)
    elif v is None:
        print(k, None)
    else:
        print(k, type(v), desc(v) if not callable(v) else "callable")

print("---- feature_names ----")
fn = st.get("feature_names")
print(type(fn), len(fn) if fn is not None else None)
if fn is not None:
    print(json.dumps(list(fn), indent=1))
print("means", getattr(st.get("feature_means"), "shape", st.get("feature_means")))
print("stds", getattr(st.get("feature_stds"), "shape", st.get("feature_stds")))
print("obs_dim", st.get("obs_dim"), "n_features", st.get("n_features"))
