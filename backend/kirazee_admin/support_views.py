from rest_framework.views import APIView
from rest_framework.response import Response
from django.db import connection
from django.utils import timezone
from datetime import timedelta
import json
from .models import SupportTicket

class SupportDashboardView(APIView):
    """
    Support Dashboard API - Isolated from main business data
    Provides support ticket metrics and statistics
    """
    
    def get(self, request):
        try:
            # Get support ticket statistics
            total_tickets = SupportTicket.objects.count()
            open_tickets = SupportTicket.objects.filter(status='open').count()
            in_progress_tickets = SupportTicket.objects.filter(status='in_progress').count()
            resolved_tickets = SupportTicket.objects.filter(status='resolved').count()
            closed_tickets = SupportTicket.objects.filter(status='closed').count()
            
            # Calculate average resolution time (in minutes)
            resolved_with_time = SupportTicket.objects.filter(
                status__in=['resolved', 'closed'],
                resolution_time_minutes__isnull=False
            )
            
            avg_resolution_time = 0
            if resolved_with_time.exists():
                total_time = sum(ticket.resolution_time_minutes for ticket in resolved_with_time)
                avg_resolution_time = total_time / resolved_with_time.count()
            
            # Get tickets by category
            category_stats = {}
            for category, _ in SupportTicket.CATEGORY_CHOICES:
                count = SupportTicket.objects.filter(category=category).count()
                category_stats[category] = count
            
            # Get tickets by priority
            priority_stats = {}
            for priority, _ in SupportTicket.PRIORITY_CHOICES:
                count = SupportTicket.objects.filter(priority=priority).count()
                priority_stats[priority] = count
            
            # Get recent tickets (last 10)
            recent_tickets = SupportTicket.objects.all()[:10]
            recent_tickets_data = []
            
            for ticket in recent_tickets:
                recent_tickets_data.append({
                    'ticket_id': ticket.ticket_id,
                    'customer_name': ticket.customer_name,
                    'subject': ticket.subject,
                    'category': ticket.get_category_display(),
                    'priority': ticket.get_priority_display(),
                    'status': ticket.get_status_display(),
                    'created_at': ticket.created_at.isoformat(),
                    'assigned_agent': ticket.assigned_agent,
                    'business_name': ticket.business_name
                })
            
            # Performance metrics
            now = timezone.now()
            last_24h = now - timedelta(hours=24)
            last_7d = now - timedelta(days=7)
            
            tickets_last_24h = SupportTicket.objects.filter(created_at__gte=last_24h).count()
            tickets_last_7d = SupportTicket.objects.filter(created_at__gte=last_7d).count()
            
            # Resolution rate
            resolution_rate = 0
            if total_tickets > 0:
                resolution_rate = ((resolved_tickets + closed_tickets) / total_tickets) * 100
            
            return Response({
                'success': True,
                'data': {
                    'summary': {
                        'total_tickets': total_tickets,
                        'open_tickets': open_tickets,
                        'in_progress_tickets': in_progress_tickets,
                        'resolved_tickets': resolved_tickets,
                        'closed_tickets': closed_tickets,
                        'avg_resolution_time_minutes': round(avg_resolution_time, 1),
                        'resolution_rate': round(resolution_rate, 1)
                    },
                    'categories': category_stats,
                    'priorities': priority_stats,
                    'recent_tickets': recent_tickets_data,
                    'performance': {
                        'tickets_last_24h': tickets_last_24h,
                        'tickets_last_7d': tickets_last_7d,
                        'resolution_rate': round(resolution_rate, 1)
                    },
                    'last_updated': now.isoformat()
                }
            })
            
        except Exception as e:
            return Response({
                'success': False,
                'message': f'Error fetching support dashboard data: {str(e)}'
            }, status=500)
