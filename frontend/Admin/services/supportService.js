import { AdminService } from './adminService';

class SupportService {
  static async getSupportDashboard() {
    try {
      const response = await AdminService.adminApiCall('/support/dashboard/');
      return response;
    } catch (error) {
      console.error('SupportService: Error fetching support dashboard:', error);
      throw error;
    }
  }

  static async getSupportTickets(status = null, category = null, priority = null) {
    try {
      let url = '/support/tickets/';
      const params = new URLSearchParams();
      
      if (status) params.append('status', status);
      if (category) params.append('category', category);
      if (priority) params.append('priority', priority);
      
      if (params.toString()) {
        url += '?' + params.toString();
      }
      
      const response = await AdminService.adminApiCall(url);
      return response;
    } catch (error) {
      console.error('SupportService: Error fetching support tickets:', error);
      throw error;
    }
  }

  static async createSupportTicket(ticketData) {
    try {
      const response = await AdminService.adminApiCall('/support/tickets/', {
        method: 'POST',
        body: JSON.stringify(ticketData)
      });
      return response;
    } catch (error) {
      console.error('SupportService: Error creating support ticket:', error);
      throw error;
    }
  }

  static async updateSupportTicket(ticketId, updateData) {
    try {
      const response = await AdminService.adminApiCall(`/support/tickets/${ticketId}/`, {
        method: 'PUT',
        body: JSON.stringify(updateData)
      });
      return response;
    } catch (error) {
      console.error('SupportService: Error updating support ticket:', error);
      throw error;
    }
  }

  static async getSupportMetrics() {
    try {
      const response = await AdminService.adminApiCall('/support/metrics/');
      return response;
    } catch (error) {
      console.error('SupportService: Error fetching support metrics:', error);
      throw error;
    }
  }

  // Transform support data for dashboard display
  static transformSupportData(apiData) {
    if (!apiData.success || !apiData.data) {
      return {
        supportTickets: {
          total: 0,
          open: 0,
          inProgress: 0,
          resolved: 0,
          closed: 0,
          averageResolutionTime: 'N/A'
        },
        customerIssues: {
          total: 0,
          orderRelated: 0,
          paymentRelated: 0,
          deliveryRelated: 0,
          accountRelated: 0,
          technicalRelated: 0
        },
        recentActivity: [],
        performance: {
          resolutionRate: 0,
          ticketsLast24h: 0,
          ticketsLast7d: 0
        }
      };
    }

    const data = apiData.data;
    
    return {
      supportTickets: {
        total: data.summary.total_tickets,
        open: data.summary.open_tickets,
        inProgress: data.summary.in_progress_tickets,
        resolved: data.summary.resolved_tickets,
        closed: data.summary.closed_tickets,
        averageResolutionTime: data.summary.avg_resolution_time_minutes 
          ? `${data.summary.avg_resolution_time_minutes} min` 
          : 'N/A'
      },
      customerIssues: {
        total: data.summary.total_tickets,
        orderRelated: data.categories.order_issue || 0,
        paymentRelated: data.categories.payment_issue || 0,
        deliveryRelated: data.categories.delivery_issue || 0,
        accountRelated: data.categories.account_issue || 0,
        technicalRelated: data.categories.technical_issue || 0
      },
      recentActivity: data.recent_tickets || [],
      performance: {
        resolutionRate: data.performance.resolution_rate || 0,
        ticketsLast24h: data.performance.tickets_last_24h || 0,
        ticketsLast7d: data.performance.tickets_last_7d || 0
      }
    };
  }
}

export { SupportService };
