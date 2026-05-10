from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from fastapi.security import OAuth2PasswordRequestForm

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserCreate, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.username == payload.username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already registered")

    existing_email = db.query(User).filter(User.email == payload.email).first()
    if existing_email:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=get_password_hash(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# @router.post("/login", response_model=TokenResponse)
# def login(payload: LoginRequest, db: Session = Depends(get_db)):
#     user = db.query(User).filter(User.username == payload.username).first()
#     if not user or not verify_password(payload.password, user.hashed_password):
#         raise HTTPException(status_code=401, detail="Invalid username or password")
#     if not user.is_active:
#         raise HTTPException(status_code=403, detail="User account is inactive")

#     access_token = create_access_token(subject=user.username)
#     return TokenResponse(access_token=access_token, user=user)


@router.post("/login", response_model=TokenResponse)
def login(
    # This change fixes the 422 error by accepting Form Data from Swagger
    payload: OAuth2PasswordRequestForm = Depends(), 
    db: Session = Depends(get_db)
):
    # Search by username (which is payload.username in the Form)
    user = db.query(User).filter(User.username == payload.username).first()
    
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    
    # Create the token using your existing security utility
    access_token = create_access_token(subject=user.username)
    
    # Return exactly what TokenResponse expects
    return {
        "access_token": access_token, 
        "token_type": "bearer", 
        "user": user
    }