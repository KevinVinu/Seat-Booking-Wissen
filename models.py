from sqlalchemy import Column, Integer, String, Date, ForeignKey
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    email = Column(String(150), unique=True)
    password = Column(String(255))
    squad_number = Column(Integer)
    batch = Column(String(1))


class Seat(Base):
    __tablename__ = "seats"

    id = Column(Integer, primary_key=True, index=True)
    seat_number = Column(String(10), unique=True)  # S1, S2, etc.
    seat_type = Column(String(20))  # 'designated' or 'floater'
    is_active = Column(Integer, default=1)  # 1 = active, 0 = inactive


class SeatBooking(Base):
    __tablename__ = "seat_bookings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    seat_id = Column(Integer, ForeignKey("seats.id"))  # linked seat
    booking_date = Column(Date)
    seat_type = Column(String(20))


class BatchSchedule(Base):
    __tablename__ = "batch_schedule"

    id = Column(Integer, primary_key=True, index=True)
    batch = Column(String(1))
    week_type = Column(Integer)
    working_days = Column(String(50))


class FloaterSeats(Base):
    __tablename__ = "floater_seats"

    booking_date = Column(Date, primary_key=True)
    total_available = Column(Integer, default=10)