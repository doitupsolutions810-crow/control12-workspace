import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mesh_health import MeshHealth

def test_converged_fleet():
    mh = MeshHealth()
    r = mh.sample({'a': 'root1', 'b': 'root1', 'c': 'root1'})
    assert r['health'] == 'healthy'
    print("PASS: converged fleet reads healthy")

def test_single_laggard():
    mh = MeshHealth()
    r = mh.sample({'a': 'root1', 'b': 'root1', 'c': 'root2'})
    assert r['health'] in ('degraded', 'partitioned')
    print("PASS: single laggard detected")

def test_split_brain():
    mh = MeshHealth()
    repairs = []
    mh.repair_callback = lambda sg, mr: repairs.append((sg, mr))
    r = mh.sample({'a': 'root1', 'b': 'root1', 'c': 'root2', 'd': 'root2'})
    assert r['health'] == 'partitioned'
    assert len(repairs) == 1
    print("PASS: split-brain partition with repair callback")

if __name__ == '__main__':
    test_converged_fleet()
    test_single_laggard()
    test_split_brain()
    print("All 3 mesh-health tests passed.")
