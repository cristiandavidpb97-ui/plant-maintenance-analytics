select
    trim(codigo) as technician_id,
    trim(nombre) as technician_name,
    trim(especialidad) as specialty,
    trim(cuadrilla) as crew
from {{ source('cmms', 'tecnicos') }}
