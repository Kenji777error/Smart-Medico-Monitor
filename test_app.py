import sys, os
sys.path.append(r'C:/Users/sree2/OneDrive/Desktop/DBMS_Proj')
from backend import create_app
app = create_app({"TESTING": True})
print('App created successfully')
