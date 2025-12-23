from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field

# --- Common ---
class RelatedEntity(BaseModel):
    id: str
    referredType: Optional[str] = Field(None, alias="@referredType")

class Characteristic(BaseModel):
    name: str
    value: Any
    type: Optional[str] = Field(None, alias="@type")

# --- TMF638 (Service) ---
class ServiceRef(RelatedEntity):
    pass

class Service(BaseModel):
    id: str
    name: str
    state: str
    serviceType: str
    relatedParty: Optional[List[RelatedEntity]] = None
    serviceRelationship: Optional[List[Dict[str, Any]]] = None
    resourceRelationship: Optional[List[RelatedEntity]] = None
    serviceCharacteristic: Optional[List[Characteristic]] = []

# --- TMF639 (Resource) ---
class Resource(BaseModel):
    id: str
    name: str
    serialNumber: Optional[str] = None
    resourceStatus: str

# --- TMF653 (Service Test) ---
class MeasureValue(BaseModel):
    value: str
    valueType: str

class TestMeasure(BaseModel):
    metricName: str
    unitOfMeasure: str
    value: MeasureValue
    ruleViolation: Optional[List[Any]] = []

class ServiceTestCreate(BaseModel):
    name: str
    mode: str
    type: str = Field(..., alias="@type")
    relatedService: RelatedEntity
    characteristic: Optional[List[Characteristic]] = []

class ServiceTest(ServiceTestCreate):
    id: Optional[str] = None
    state: str = "pending"
    startDateTime: Optional[str] = None
    endDateTime: Optional[str] = None
    testMeasure: Optional[List[TestMeasure]] = None
    
    class Config:
        populate_by_name = True
