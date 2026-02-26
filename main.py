from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import models
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from datetime import datetime, timedelta

models.Base.metadata.create_all(bind=engine)

app = FastAPI()

templates = Jinja2Templates(directory="templates")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    
    user = db.query(models.User).filter(models.User.email == email).first()

    if not user or user.password != password:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid Credentials"})

    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(key="user_id", value=str(user.id))
    return response



@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user_id = request.cookies.get("user_id")

    if not user_id:
        return RedirectResponse("/")

    user = db.query(models.User).filter(models.User.id == user_id).first()

    if not user:
        return RedirectResponse("/")

    # Determine current week type (1 or 2)
    today = datetime.today()
    week_number = today.isocalendar()[1]
    week_type = 1 if week_number % 2 == 1 else 2

    # Fetch batch schedule using ORM
    schedule = db.query(models.BatchSchedule).filter(
        models.BatchSchedule.batch == user.batch,
        models.BatchSchedule.week_type == week_type
    ).first()

    # Get designated days safely
    designated_days = schedule.working_days.split(",") if schedule else []

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "designated_days": designated_days
    })

@app.get("/booking", response_class=HTMLResponse)
def booking_page(request: Request, db: Session = Depends(get_db)):
    user_id = request.cookies.get("user_id")

    if not user_id:
        return RedirectResponse("/")

    user = db.query(models.User).filter(models.User.id == user_id).first()

    # Generate next 14 days
    today = datetime.today()
    upcoming_days = []

    for i in range(15):
        day = today + timedelta(days=i)
        if day.weekday() < 5:  # skip weekends
            upcoming_days.append(day)

    # Get floater seats for each date
    floater_data = {}
    for d in upcoming_days:
        fs = db.query(models.FloaterSeats).filter(
            models.FloaterSeats.booking_date == d.date()
        ).first()
        floater_data[str(d.date())] = fs.total_available if fs else 10

    return templates.TemplateResponse("booking.html", {
        "request": request,
        "user": user,
        "upcoming_days": upcoming_days,
        "floater_data": floater_data
    })

# main.py - Add this at startup to initialize seats
@app.on_event("startup")
def startup_event():
    db = SessionLocal()
    
    # Check if seats table is empty
    seat_count = db.query(models.Seat).count()
    if seat_count == 0:
        # Create 10 floater seats (S1-S10)
        for i in range(1, 11):
            seat = models.Seat(
                seat_number=f"S{i}",
                seat_type="floater",
                is_active=1
            )
            db.add(seat)
        
        # Create 40 designated seats (S11-S50)
        for i in range(11, 51):
            seat = models.Seat(
                seat_number=f"S{i}",
                seat_type="designated",
                is_active=1
            )
            db.add(seat)
        
        db.commit()
    
    db.close()

# Update your book_seat endpoint
@app.post("/book")
def book_seat(
    request: Request,
    booking_date: str = Form(...),
    seat_number: str = Form(...),
    db: Session = Depends(get_db)
):
    user_id = request.cookies.get("user_id")
    if not user_id:
        return {"error": "Not logged in"}
    
    user = db.query(models.User).filter(models.User.id == user_id).first()
    
    booking_date_obj = datetime.strptime(booking_date, "%Y-%m-%d")
    today = datetime.today()

    # ❌ No weekends
    if booking_date_obj.weekday() >= 5:
        return {"error": "Cannot book on weekend"}

    # Determine week type
    week_number = booking_date_obj.isocalendar()[1]
    week_type = 1 if week_number % 2 == 1 else 2

    schedule = db.query(models.BatchSchedule).filter(
        models.BatchSchedule.batch == user.batch,
        models.BatchSchedule.week_type == week_type
    ).first()

    designated_days = schedule.working_days.split(",") if schedule else []
    day_name = booking_date_obj.strftime("%a").upper()[:3]
    is_designated = day_name in designated_days

    # Get the seat
    seat = db.query(models.Seat).filter(models.Seat.seat_number == seat_number).first()
    if not seat:
        return {"error": "Invalid seat"}

    # Check if seat type matches the day type
    if is_designated and seat.seat_type != "designated":
        return {"error": "This is a floater seat. Today is your designated day, use designated seats (S11-S50)"}
    
    if not is_designated and seat.seat_type != "floater":
        return {"error": "This is a designated seat. Today is floater day, use floater seats (S1-S10)"}

    # Rule 1: Designated → within 14 days
    if is_designated:
        if booking_date_obj > today + timedelta(days=14):
            return {"error": "Can only book designated seat within 14 days"}

    # Rule 2: Floater → tomorrow only & after 3PM
    else:
        if booking_date_obj.date() != (today + timedelta(days=1)).date():
            return {"error": "Floater can only be booked one day before"}

        if today.hour < 15:
            return {"error": "Floater booking allowed only after 3PM"}

        # Check floater availability
        floater = db.query(models.FloaterSeats).filter(
            models.FloaterSeats.booking_date == booking_date_obj.date()
        ).first()

        if not floater:
            floater = models.FloaterSeats(
                booking_date=booking_date_obj.date(),
                total_available=10
            )
            db.add(floater)
            db.commit()

        if floater.total_available <= 0:
            return {"error": "No floater seats available"}

    # Check if seat is already booked for this date
    existing_booking = db.query(models.SeatBooking).filter(
        models.SeatBooking.seat_id == seat.id,
        models.SeatBooking.booking_date == booking_date_obj.date()
    ).first()

    if existing_booking:
        return {"error": "This seat is already booked for this day"}

    # Check if user already has a booking for this date
    user_booking = db.query(models.SeatBooking).filter(
        models.SeatBooking.user_id == user_id,
        models.SeatBooking.booking_date == booking_date_obj.date()
    ).first()

    if user_booking:
        return {"error": "You already have a booking for this day"}

    # Create booking
    new_booking = models.SeatBooking(
        user_id=user_id,
        seat_id=seat.id,
        booking_date=booking_date_obj.date(),
        seat_type="designated" if is_designated else "floater"
    )

    db.add(new_booking)
    
    # Update floater count if it's a floater booking
    if not is_designated:
        floater.total_available -= 1
    
    db.commit()

    return {"success": True, "message": "Seat booked successfully"}

# Update release endpoint
@app.post("/release")
def release_seat(
    request: Request,
    booking_date: str = Form(...),
    db: Session = Depends(get_db)
):
    user_id = request.cookies.get("user_id")
    if not user_id:
        return {"error": "Not logged in"}

    booking_date_obj = datetime.strptime(booking_date, "%Y-%m-%d").date()

    booking = db.query(models.SeatBooking).filter(
        models.SeatBooking.user_id == user_id,
        models.SeatBooking.booking_date == booking_date_obj
    ).first()

    if not booking:
        return {"error": "No booking found"}

    # If releasing a floater seat, increase floater count
    if booking.seat_type == "floater":
        floater = db.query(models.FloaterSeats).filter(
            models.FloaterSeats.booking_date == booking_date_obj
        ).first()
        
        if floater:
            floater.total_available += 1

    db.delete(booking)
    db.commit()

    return {"success": True, "message": "Seat released successfully"}

# Add endpoint to get bookings for a specific date
@app.get("/api/bookings/{date}")
def get_bookings(date: str, db: Session = Depends(get_db)):
    date_obj = datetime.strptime(date, "%Y-%m-%d").date()
    
    bookings = db.query(
        models.SeatBooking,
        models.Seat.seat_number,
        models.User.id.label("user_id")
    ).join(
        models.Seat, models.SeatBooking.seat_id == models.Seat.id
    ).join(
        models.User, models.SeatBooking.user_id == models.User.id
    ).filter(
        models.SeatBooking.booking_date == date_obj
    ).all()
    
    result = {}
    for booking, seat_number, user_id in bookings:
        result[seat_number] = {
            "user_id": user_id,
            "seat_type": booking.seat_type
        }
    
    return result