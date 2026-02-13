#!/usr/bin/env python
import os
import django
import sys

# Add the backend directory to Python path
sys.path.append(r'c:\Users\megha\OneDrive\Desktop\kira\backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kirazee.settings')

# Setup Django
django.setup()

from django.db import connection

def create_support_tickets_table():
    """Create support_tickets table directly"""
    cursor = connection.cursor()
    
    try:
        # Drop table if it exists (to start fresh)
        cursor.execute("DROP TABLE IF EXISTS support_tickets")
        print("Dropped existing support_tickets table (if any)")
        
        # Create the table
        create_table_sql = """
        CREATE TABLE support_tickets (
            ticket_id VARCHAR(20) PRIMARY KEY,
            customer_name VARCHAR(100) NOT NULL,
            customer_email VARCHAR(100) NOT NULL,
            customer_phone VARCHAR(20),
            subject VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            category VARCHAR(20) NOT NULL,
            priority VARCHAR(10) NOT NULL DEFAULT 'medium',
            status VARCHAR(15) NOT NULL DEFAULT 'open',
            assigned_agent VARCHAR(100),
            resolution_notes TEXT,
            resolution_time_minutes INT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            resolved_at DATETIME,
            order_id VARCHAR(50),
            business_name VARCHAR(100),
            customer_rating INT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """
        
        cursor.execute(create_table_sql)
        print("✅ support_tickets table created successfully!")
        
        # Verify table exists
        cursor.execute("SHOW TABLES LIKE 'support_tickets'")
        result = cursor.fetchall()
        
        if result:
            print(f"✅ Table confirmed: {result[0][0]}")
            
            # Show table structure
            cursor.execute("DESCRIBE support_tickets")
            columns = cursor.fetchall()
            print("\n📊 Table structure:")
            for column in columns:
                print(f"   {column[0]} - {column[1]}")
        else:
            print("❌ Table not found after creation")
            
    except Exception as e:
        print(f"❌ Error creating table: {e}")
        return False
    
    return True

if __name__ == "__main__":
    print("🔧 Creating support_tickets table in kirazee_dev database...")
    success = create_support_tickets_table()
    
    if success:
        print("\n🎉 Table creation completed!")
        print("📋 You can now run: python manage.py populate_support_tickets")
    else:
        print("\n💥 Table creation failed!")
