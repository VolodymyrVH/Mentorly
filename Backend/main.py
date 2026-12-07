from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from contextlib import asynccontextmanager

from core.database import init_db
from api import auth, users, disciplines, mentors, sessions, languages, reviews, schedule

from models.users import *
from models.disciplines import *
from models.mentors import *
from models.sessions import *
from models.languages import *
from models.schedule import *
from models.reviews import *

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(lifespan=lifespan)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(disciplines.router)
app.include_router(mentors.router)
app.include_router(sessions.router)
app.include_router(languages.router)
app.include_router(reviews.router)
app.include_router(schedule.router)

@app.get("/")
def read_root():
    return {"stauts": "ok"}