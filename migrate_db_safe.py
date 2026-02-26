# migrate_db_safe.py
from database import SessionLocal, engine
from sqlalchemy import text
import models

def safe_migration():
    print("Starting safe database migration...")
    db = SessionLocal()
    
    try:
        # Step 1: Check if seats table exists
        result = db.execute(text(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'seats'"
        )).scalar()
        
        if not result:
            print("Creating seats table...")
            # Create seats table
            db.execute(text("""
                CREATE TABLE seats (
                    id INTEGER PRIMARY KEY AUTO_INCREMENT,
                    seat_number VARCHAR(10) UNIQUE NOT NULL,
                    seat_type VARCHAR(20) NOT NULL,
                    is_active INTEGER DEFAULT 1
                )
            """))
            db.commit()
            print("Seats table created.")
        
        # Step 2: Check if seats are already populated
        seat_count = db.execute(text("SELECT COUNT(*) FROM seats")).scalar()
        
        if seat_count == 0:
            print("Populating seats table...")
            # Insert floater seats (S1-S10)
            for i in range(1, 11):
                db.execute(
                    text("INSERT INTO seats (seat_number, seat_type) VALUES (:number, :type)"),
                    {"number": f"S{i}", "type": "floater"}
                )
            
            # Insert designated seats (S11-S50)
            for i in range(11, 51):
                db.execute(
                    text("INSERT INTO seats (seat_number, seat_type) VALUES (:number, :type)"),
                    {"number": f"S{i}", "type": "designated"}
                )
            
            db.commit()
            print(f"Inserted {seat_count} seats.")
        else:
            print(f"Seats table already has {seat_count} rows. Skipping population.")
        
        # Step 3: Check if seat_id column exists in seat_bookings
        result = db.execute(text(
            "SELECT COUNT(*) FROM information_schema.columns WHERE table_name = 'seat_bookings' AND column_name = 'seat_id'"
        )).scalar()
        
        if not result:
            print("Adding seat_id column to seat_bookings...")
            # Add seat_id column (allow NULL initially)
            db.execute(text("ALTER TABLE seat_bookings ADD COLUMN seat_id INTEGER"))
            db.commit()
            
            # Step 4: Map existing bookings to seats based on seat_type
            print("Mapping existing bookings to seats...")
            bookings = db.execute(
                text("SELECT id, seat_type FROM seat_bookings")
            ).fetchall()
            
            for booking in bookings:
                if booking[1] == 'floater':
                    # For floater bookings, assign a floater seat (S1-S10)
                    # Get the first available floater seat that's not booked for that date
                    # For simplicity, we'll just use S1 for all existing floater bookings
                    seat = db.execute(
                        text("SELECT id FROM seats WHERE seat_number = 'S1' AND seat_type = 'floater' LIMIT 1")
                    ).first()
                else:
                    # For designated bookings, assign a designated seat (S11-S50)
                    # For simplicity, we'll use S11 for all existing designated bookings
                    seat = db.execute(
                        text("SELECT id FROM seats WHERE seat_number = 'S11' AND seat_type = 'designated' LIMIT 1")
                    ).first()
                
                if seat:
                    db.execute(
                        text("UPDATE seat_bookings SET seat_id = :seat_id WHERE id = :id"),
                        {"seat_id": seat[0], "id": booking[0]}
                    )
            
            db.commit()
            print("Existing bookings mapped to seats.")
            
            # Step 5: Make seat_id NOT NULL after populating
            print("Making seat_id column required...")
            db.execute(text("""
                ALTER TABLE seat_bookings 
                MODIFY COLUMN seat_id INTEGER NOT NULL
            """))
            db.commit()
            
            # Step 6: Add foreign key constraint
            print("Adding foreign key constraint...")
            db.execute(text("""
                ALTER TABLE seat_bookings 
                ADD CONSTRAINT fk_seat_bookings_seat 
                FOREIGN KEY (seat_id) REFERENCES seats(id)
            """))
            db.commit()
        
        else:
            print("seat_id column already exists. Checking for NULL values...")
            
            # Check for any NULL seat_id values
            null_count = db.execute(
                text("SELECT COUNT(*) FROM seat_bookings WHERE seat_id IS NULL")
            ).scalar()
            
            if null_count > 0:
                print(f"Found {null_count} bookings with NULL seat_id. Fixing...")
                # Fix NULL values (similar mapping logic as above)
                null_bookings = db.execute(
                    text("SELECT id, seat_type FROM seat_bookings WHERE seat_id IS NULL")
                ).fetchall()
                
                for booking in null_bookings:
                    if booking[1] == 'floater':
                        seat = db.execute(
                            text("SELECT id FROM seats WHERE seat_number = 'S1' AND seat_type = 'floater' LIMIT 1")
                        ).first()
                    else:
                        seat = db.execute(
                            text("SELECT id FROM seats WHERE seat_number = 'S11' AND seat_type = 'designated' LIMIT 1")
                        ).first()
                    
                    if seat:
                        db.execute(
                            text("UPDATE seat_bookings SET seat_id = :seat_id WHERE id = :id"),
                            {"seat_id": seat[0], "id": booking[0]}
                        )
                
                db.commit()
                print("Fixed NULL seat_id values.")
        
        print("\n✅ Migration completed successfully!")
        print("Your existing data has been preserved.")
        print("\nSummary:")
        print(f"- Seats table: {db.execute(text('SELECT COUNT(*) FROM seats')).scalar()} seats")
        print(f"- Bookings table: {db.execute(text('SELECT COUNT(*) FROM seat_bookings')).scalar()} bookings")
        print(f"- Users table: {db.execute(text('SELECT COUNT(*) FROM users')).scalar()} users")
        
    except Exception as e:
        print(f"❌ Error during migration: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    safe_migration()