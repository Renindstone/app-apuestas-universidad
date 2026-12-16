import os

os.environ |= {"JWT_SECRET": "secreto-de-pruebas-con-mas-de-32-caracteres", "CLAVE_INTERNA": "interna",
               "PANEL_URL": "http://localhost:8090", "EUREKA_URL": ""}
