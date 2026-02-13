from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, datetime
import random
from kirazee_admin.models import SupportTicket

class Command(BaseCommand):
    help = 'Populate support tickets table with sample data for Support Dashboard'

    def handle(self, *args, **options):
        self.stdout.write('Creating sample support tickets...')
        
        # Clear existing tickets
        SupportTicket.objects.all().delete()
        self.stdout.write('Cleared existing support tickets')
        
        # Sample data
        customers = [
            {'name': 'Rahul Sharma', 'email': 'rahul.s@email.com', 'phone': '9876543210'},
            {'name': 'Priya Patel', 'email': 'priya.p@email.com', 'phone': '9876543211'},
            {'name': 'Amit Kumar', 'email': 'amit.k@email.com', 'phone': '9876543212'},
            {'name': 'Sneha Reddy', 'email': 'sneha.r@email.com', 'phone': '9876543213'},
            {'name': 'Vikram Singh', 'email': 'vikram.s@email.com', 'phone': '9876543214'},
            {'name': 'Anjali Gupta', 'email': 'anjali.g@email.com', 'phone': '9876543215'},
            {'name': 'Rohit Verma', 'email': 'rohit.v@email.com', 'phone': '9876543216'},
            {'name': 'Kavita Nair', 'email': 'kavita.n@email.com', 'phone': '9876543217'},
            {'name': 'Arjun Mehta', 'email': 'arjun.m@email.com', 'phone': '9876543218'},
            {'name': 'Divya Choudhary', 'email': 'divya.c@email.com', 'phone': '9876543219'},
        ]
        
        businesses = ['Ecomall360', 'RK supermarket', 'EMBER & FLAME', 'DILLI GALLI', 'The Fort Royal Biryani', 'MASALA HOUSE']
        
        subjects = [
            'Order not delivered on time',
            'Payment failed but amount deducted',
            'Wrong items delivered',
            'Unable to place order',
            'Account login issues',
            'Delivery partner behavior issue',
            'Food quality complaint',
            'Refund not processed',
            'App not working properly',
            'Restaurant closed unexpectedly',
            'Delivery address issues',
            'Promo code not working',
            'Order cancellation problem',
            'Missing items in order',
            'Late delivery compensation'
        ]
        
        descriptions = [
            'I placed an order 2 hours ago and it\'s still showing as preparing. The estimated delivery time was 45 minutes.',
            'My payment was successful but the order was cancelled. I haven\'t received my refund yet.',
            'I ordered Chicken Biryani but received Veg Biryani. This is completely wrong.',
            'The app keeps crashing when I try to add items to cart. Please fix this issue.',
            'I forgot my password and the reset link is not working. Please help me access my account.',
            'The delivery partner was very rude and didn\'t follow proper COVID safety protocols.',
            'The food was cold and tasted bad. This is not the quality I expect from this restaurant.',
            'I cancelled my order within 5 minutes but still haven\'t received my refund after 24 hours.',
            'The app is not loading properly on my phone. I\'m using the latest version.',
            'The restaurant was marked as open but when I tried to order, it said they\'re closed.',
            'The delivery partner went to the wrong address despite clear instructions.',
            'My promo code was valid but it showed as expired during checkout.',
            'The order was automatically cancelled due to restaurant unavailability, but I wasn\'t notified.',
            'I ordered 2 items but only received 1. The missing item was charged to my bill.',
            'My order was 45 minutes late. I want compensation for the delay.'
        ]
        
        agents = ['Sarah Johnson', 'Mike Wilson', 'Emily Davis', 'John Smith', 'Lisa Anderson']
        
        # Create sample tickets
        ticket_counter = 1000
        created_tickets = []
        
        for i in range(25):  # Create 25 sample tickets
            customer = random.choice(customers)
            business = random.choice(businesses)
            subject = random.choice(subjects)
            description = random.choice(descriptions)
            category = random.choice([choice[0] for choice in SupportTicket.CATEGORY_CHOICES])
            priority = random.choice([choice[0] for choice in SupportTicket.PRIORITY_CHOICES])
            
            # Vary the status distribution
            status_weights = ['open'] * 8 + ['in_progress'] * 5 + ['resolved'] * 4 + ['closed'] * 3
            status = random.choice(status_weights)
            
            # Generate ticket ID
            ticket_id = f"TK{ticket_counter:06d}"
            ticket_counter += 1
            
            # Create ticket with different timestamps
            days_ago = random.randint(0, 30)
            hours_ago = random.randint(0, 23)
            created_at = timezone.now() - timedelta(days=days_ago, hours=hours_ago)
            
            ticket = SupportTicket.objects.create(
                ticket_id=ticket_id,
                customer_name=customer['name'],
                customer_email=customer['email'],
                customer_phone=customer['phone'],
                subject=subject,
                description=description,
                category=category,
                priority=priority,
                status=status,
                business_name=business,
                order_id=f"ORD{random.randint(10000, 99999)}" if random.random() > 0.3 else None,
                created_at=created_at,
                updated_at=created_at
            )
            
            # Add resolution details for resolved/closed tickets
            if status in ['resolved', 'closed']:
                ticket.assigned_agent = random.choice(agents)
                ticket.resolution_time_minutes = random.randint(15, 180)
                ticket.resolution_notes = f"Issue resolved by contacting customer and {business}. Customer was satisfied with the resolution."
                ticket.resolved_at = created_at + timedelta(minutes=ticket.resolution_time_minutes)
                ticket.customer_rating = random.randint(3, 5)
                ticket.save()
            
            # Add agent assignment for in-progress tickets
            elif status == 'in_progress':
                ticket.assigned_agent = random.choice(agents)
                ticket.save()
            
            created_tickets.append(ticket)
        
        # Display summary
        total_tickets = SupportTicket.objects.count()
        open_tickets = SupportTicket.objects.filter(status='open').count()
        in_progress_tickets = SupportTicket.objects.filter(status='in_progress').count()
        resolved_tickets = SupportTicket.objects.filter(status='resolved').count()
        closed_tickets = SupportTicket.objects.filter(status='closed').count()
        
        self.stdout.write(self.style.SUCCESS(f'Successfully created {total_tickets} support tickets!'))
        self.stdout.write(f'  - Open: {open_tickets}')
        self.stdout.write(f'  - In Progress: {in_progress_tickets}')
        self.stdout.write(f'  - Resolved: {resolved_tickets}')
        self.stdout.write(f'  - Closed: {closed_tickets}')
        
        # Show category breakdown
        self.stdout.write('\nCategory breakdown:')
        for category, _ in SupportTicket.CATEGORY_CHOICES:
            count = SupportTicket.objects.filter(category=category).count()
            self.stdout.write(f'  - {category.replace("_", " ").title()}: {count}')
        
        # Show priority breakdown
        self.stdout.write('\nPriority breakdown:')
        for priority, _ in SupportTicket.PRIORITY_CHOICES:
            count = SupportTicket.objects.filter(priority=priority).count()
            self.stdout.write(f'  - {priority.title()}: {count}')
        
        self.stdout.write(self.style.SUCCESS('Support tickets population completed!'))
