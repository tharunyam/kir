import React, { useState, useEffect, useCallback } from 'react';
import { AdminService } from '../services/adminService';
import '../../css/admin/OrderManagement.css';
import { FaChevronDown, FaTimes, FaSearch, FaFilter, FaClipboardList, FaStore, FaUser, FaMotorcycle } from 'react-icons/fa';
import { MdRefresh } from 'react-icons/md';

const OrderManagement = () => {
  console.log('OrderManagement component rendered');
  
  // Helper function to format status display
  const getStatusDisplay = (order) => {
    if ((order.status === 'delivered' || order.status === 'completed') && 
        order.order_type?.toLowerCase() === 'pickup') {
      return 'COMPLETED';
    }
    return order.status.toUpperCase();
  };
  
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filters, setFilters] = useState({
    status: '',
    order_type: '',
    business_id: '',
    page: 1,
    limit: 10
  });
  const [pagination, setPagination] = useState({});
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [showStatusModal, setShowStatusModal] = useState(false);
  const [showDetailsModal, setShowDetailsModal] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  
  // Enhanced status update modal states
  const [deliveryPartners, setDeliveryPartners] = useState([]);
  const [selectedDeliveryPartner, setSelectedDeliveryPartner] = useState(null);
  const [loadingPartners, setLoadingPartners] = useState(false);
  const [selectedStatus, setSelectedStatus] = useState('');
  
  // Custom dropdown states
  const [statusDropdownOpen, setStatusDropdownOpen] = useState(false);
  const [orderTypeDropdownOpen, setOrderTypeDropdownOpen] = useState(false);
  const [searchTimeout, setSearchTimeout] = useState(null);
  
  // Removed sidebar state - now handled by AdminDashboard

  const fetchOrders = useCallback(async () => {
    try {
      console.log('Fetching orders with filters:', filters);
      setLoading(true);
      setError(null);
      
      // Fetch real data from admin API
      const response = await AdminService.getAllOrders(filters);
      console.log('Orders API response:', response);
      
      setOrders(response.orders || []);
      setPagination(response.pagination || {});
    } catch (err) {
      setError('Failed to fetch orders');
      console.error('Orders fetch error:', err);
      
      // Fallback to mock data if API fails
      const mockResponse = {
        success: true,
        message: "Orders retrieved successfully",
        pagination: {
          total_orders: 1250,
          current_page: 1,
          per_page: 20,
          total_pages: 63,
          has_next_page: true,
          has_prev_page: false
        },
        orders: [
          {
            order_system: "standard",
            order_id: 1001,
            order_number: "ORD-1001-2025",
            status: "confirmed",
            order_type: "delivery",
            total_amount: 350.50,
            created_at: "2025-09-26T14:30:00Z",
            business_id: "KIR123456789",
            business_name: "Spicy Bites Restaurant",
            customer_name: "John Doe",
            customer_phone: "+1234567890",
            delivery_partner_name: "Mike Wilson",
            delivery_partner_phone: "+1555123456"
          },
          {
            order_system: "grocery",
            order_id: 2001,
            order_number: "GRO-2001",
            status: "packed",
            order_type: "delivery",
            total_amount: 125.75,
            created_at: "2025-09-26T15:15:00Z",
            business_id: "KIR987654321",
            business_name: "Fresh Mart Grocery",
            customer_name: "Jane Smith",
            customer_phone: "+0987654321",
            delivery_partner_name: null,
            delivery_partner_phone: null
          },
          {
            order_system: "standard",
            order_id: 1002,
            order_number: "ORD-1002-2025",
            status: "pending",
            order_type: "pickup",
            total_amount: 89.25,
            created_at: "2025-09-26T15:45:00Z",
            business_id: "KIR147712008250351",
            business_name: "DILLI GALLI",
            customer_name: "Alice Johnson",
            customer_phone: "+1122334455",
            delivery_partner_name: null,
            delivery_partner_phone: null
          },
          {
            order_system: "standard",
            order_id: 1003,
            order_number: "ORD-1003-2025",
            status: "assigned",
            order_type: "dine_in",
            total_amount: 245.00,
            created_at: "2025-09-26T16:00:00Z",
            business_id: "KIR147712008250351",
            business_name: "DILLI GALLI",
            customer_name: "Bob Wilson",
            customer_phone: "+9988776655",
            delivery_partner_name: "Sarah Connor",
            delivery_partner_phone: "+1555987654"
          }
        ]
      };
      
      setOrders(mockResponse.orders);
      setPagination(mockResponse.pagination);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders]);

  // Close dropdowns when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (statusDropdownOpen && !event.target.closest('.status-dropdown')) {
        setStatusDropdownOpen(false);
      }
      if (orderTypeDropdownOpen && !event.target.closest('.order-type-dropdown')) {
        setOrderTypeDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [statusDropdownOpen, orderTypeDropdownOpen]);

  // Cleanup search timeout on unmount
  useEffect(() => {
    return () => {
      if (searchTimeout) {
        clearTimeout(searchTimeout);
      }
    };
  }, [searchTimeout]);

  const handleFilterChange = (key, value) => {
    console.log(`Filter change: ${key} = ${value}`);
    setFilters(prev => {
      const newFilters = {
        ...prev,
        [key]: value,
        page: key === 'page' ? value : 1 // Reset to first page when filter changes, except for page changes
      };
      console.log('New filters:', newFilters);
      return newFilters;
    });
  };

  const handlePageChange = (newPage) => {
    if (newPage >= 1 && newPage <= pagination.total_pages) {
      setFilters(prev => ({
        ...prev,
        page: newPage
      }));
    }
  };

  const handleSearchChange = (value) => {
    // Clear existing timeout
    if (searchTimeout) {
      clearTimeout(searchTimeout);
    }

    // Set new timeout for debounced search
    const newTimeout = setTimeout(() => {
      handleFilterChange('business_id', value);
    }, 300); // 300ms delay

    setSearchTimeout(newTimeout);
  };

  const clearFilters = () => {
    setFilters({
      status: '',
      order_type: '',
      business_id: '',
      page: 1,
      limit: 10
    });
  };

  // Fetch available delivery partners
  const fetchDeliveryPartners = async () => {
    try {
      setLoadingPartners(true);
      const response = await AdminService.getAllDeliveryProviders({ 
        page: 1, 
        limit: 50,
        status: 'Available' // Only fetch available partners
      });
      setDeliveryPartners(response.providers || []);
    } catch (err) {
      console.error('Failed to fetch delivery partners:', err);
      setDeliveryPartners([]);
    } finally {
      setLoadingPartners(false);
    }
  };

  // Open status update modal and fetch delivery partners
  const handleOpenStatusModal = (order) => {
    setSelectedOrder(order);
    setSelectedStatus('');
    setSelectedDeliveryPartner(null);
    setShowStatusModal(true);
    fetchDeliveryPartners();
  };

  // Open order details modal
  const handleOpenDetailsModal = async (order) => {
    try {
      setLoading(true);
      setError(null);
      
      // Fetch detailed order information from API
      const response = await AdminService.getOrderDetails(order.order_id);
      
      if (response.success && response.data) {
        setSelectedOrder(response.data.order);
        setShowDetailsModal(true);
      } else {
        setError('Failed to fetch order details');
      }
    } catch (err) {
      console.error('Failed to fetch order details:', err);
      setError('Failed to load order details. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  // Handle status selection
  const handleStatusSelection = (status) => {
    setSelectedStatus(status);
    // Clear delivery partner selection if not assigning
    if (status !== 'assigned') {
      setSelectedDeliveryPartner(null);
    }
  };

  // Handle final status update
  const handleStatusUpdate = async () => {
    if (!selectedStatus) {
      setError('Please select a status');
      return;
    }

    // Check if delivery partner is required for assignment
    if (selectedStatus === 'assigned' && !selectedDeliveryPartner) {
      setError('Please select a delivery partner for assignment');
      return;
    }

    try {
      setUpdatingStatus(true);
      setError(null);

      if (selectedStatus === 'assigned' && selectedDeliveryPartner) {
        // Use assignment API if assigning to delivery partner
        await AdminService.assignDeliveryPartner(
          selectedOrder.order_id,
          selectedDeliveryPartner.provider_id,
          selectedOrder.order_system || 'standard'
        );
      } else {
        // Use regular status update API
        await AdminService.updateOrderStatus(
          selectedOrder.order_id,
          selectedStatus,
          selectedOrder.order_system || 'standard'
        );
      }
      
      // Update local state
      setOrders(prev => prev.map(order => 
        order.order_id === selectedOrder.order_id 
          ? { ...order, status: selectedStatus }
          : order
      ));
      
      setShowStatusModal(false);
      setSelectedOrder(null);
      setSelectedStatus('');
      setSelectedDeliveryPartner(null);
    } catch (err) {
      console.error('Status update failed:', err);
      setError('Failed to update order status');
    } finally {
      setUpdatingStatus(false);
    }
  };

  const getStatusColor = (status) => {
    return AdminService.getStatusColor(status);
  };

  const formatCurrency = (amount) => {
    return AdminService.formatCurrency(amount);
  };

  const formatDate = (dateString) => {
    return AdminService.formatDate(dateString);
  };

  const statusOptions = [
    'pending', 'notified', 'confirmed', 'preparing', 'ready', 'assigned',
    'picked_up', 'travelling', 'out_for_delivery', 'delivered',
    'completed', 'cancelled'
  ];

  console.log('OrderManagement render state:', { loading, error, orders: orders.length });

  if (loading) {
    return (
      <div className="order-management-loading">
        <div className="loading-spinner"></div>
        <p>Loading orders...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="order-management-error">
        <h3>Error Loading Orders</h3>
        <p>{error}</p>
        <button 
          onClick={() => {
            setError(null);
            fetchOrders();
          }}
          style={{
            background: '#F55D00',
            color: 'white',
            border: 'none',
            padding: '6px 12px',
            borderRadius: '6px',
            cursor: 'pointer',
            fontSize: '12px',
            fontWeight: '500'
          }}
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="order-management">
        {/* Header */}
        <div className="order-management-header">
          <div className="header-content">
            <div className="header-text">
              <h2>Order Management</h2>
              <p>Real-time oversight and manual intervention for all order types</p>
            </div>
            
            {/* Pagination in Header */}
            {pagination.total_pages > 1 && (
              <div className="header-pagination">
                <button 
                  disabled={!pagination.has_prev_page || pagination.current_page <= 1}
                  onClick={() => handlePageChange(pagination.current_page - 1)}
                  className="pagination-btn"
                >
                  ◀
                </button>
                
                <div className="page-info-header">
                  <input 
                    type="number" 
                    min="1" 
                    max={pagination.total_pages}
                    value={pagination.current_page}
                    onChange={(e) => {
                      const page = parseInt(e.target.value);
                      if (page >= 1 && page <= pagination.total_pages) {
                        handlePageChange(page);
                      }
                    }}
                    className="page-input"
                  />
                  <span>of {pagination.total_pages}</span>
                </div>
                
                <button 
                  disabled={!pagination.has_next_page || pagination.current_page >= pagination.total_pages}
                  onClick={() => handlePageChange(pagination.current_page + 1)}
                  className="pagination-btn"
                >
                  ▶
                </button>
              </div>
            )}
          </div>
        </div>

      {/* Filters */}
      <div className="order-filters">
        <div className="filter-group">
          <label>Status</label>
          <div className="status-dropdown custom-dropdown">
            <div 
              className="dropdown-input"
              onClick={() => setStatusDropdownOpen(!statusDropdownOpen)}
            >
              <span className="dropdown-placeholder">
                {filters.status ? statusOptions.find(s => s === filters.status)?.replace('_', ' ').toUpperCase() || filters.status : 'All Statuses'}
              </span>
              <FaChevronDown className={`dropdown-arrow ${statusDropdownOpen ? 'open' : ''}`} />
            </div>
            {statusDropdownOpen && (
              <div className="dropdown-menu">
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('status', '');
                    setStatusDropdownOpen(false);
                  }}
                >
                  All Statuses
                </div>
                {statusOptions.map(status => (
                  <div 
                    key={status}
                    className="dropdown-option"
                    onClick={() => {
                      handleFilterChange('status', status);
                      setStatusDropdownOpen(false);
                    }}
                  >
                    {status.replace('_', ' ').toUpperCase()}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="filter-group">
          <label>Order Type</label>
          <div className="order-type-dropdown custom-dropdown">
            <div 
              className="dropdown-input"
              onClick={() => setOrderTypeDropdownOpen(!orderTypeDropdownOpen)}
            >
              <span className="dropdown-placeholder">
                {filters.order_type === 'delivery' ? 'Delivery' :
                 filters.order_type === 'pickup' ? 'Pickup' :
                 filters.order_type === 'dine-in' ? 'Dine In' :
                 filters.order_type === 'takeaway' ? 'Takeaway' :
                 'All Types'}
              </span>
              <FaChevronDown className={`dropdown-arrow ${orderTypeDropdownOpen ? 'open' : ''}`} />
            </div>
            {orderTypeDropdownOpen && (
              <div className="dropdown-menu">
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('order_type', '');
                    setOrderTypeDropdownOpen(false);
                  }}
                >
                  All Types
                </div>
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('order_type', 'delivery');
                    setOrderTypeDropdownOpen(false);
                  }}
                >
                  Delivery
                </div>
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('order_type', 'pickup');
                    setOrderTypeDropdownOpen(false);
                  }}
                >
                  Pickup
                </div>
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('order_type', 'dine-in');
                    setOrderTypeDropdownOpen(false);
                  }}
                >
                  Dine In
                </div>
                <div 
                  className="dropdown-option"
                  onClick={() => {
                    handleFilterChange('order_type', 'takeaway');
                    setOrderTypeDropdownOpen(false);
                  }}
                >
                  Takeaway
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="filter-group search-group">
          <label>Business ID</label>
          <div className="search-input-wrapper">
            <input 
              type="text"
              placeholder="Enter business ID"
              value={filters.business_id}
              onChange={(e) => handleSearchChange(e.target.value)}
            />
          </div>
        </div>

        <div className="filter-actions">
          <button className="clear-btn" onClick={clearFilters}>
            Clear Filters
          </button>
          <button className="refresh-btn" onClick={fetchOrders}>
            <MdRefresh className="refresh-icon" />
            Refresh
          </button>
        </div>
      </div>

      {/* Error Display */}
      {error && (
        <div className="error-message">
          {error}
          <button onClick={() => setError(null)}>×</button>
        </div>
      )}

      {/* Orders Table */}
      <div className="orders-table-container">
          {orders.length === 0 ? (
          <div style={{ 
            textAlign: 'center', 
            padding: '40px', 
            background: 'white', 
            borderRadius: '8px',
            border: '1px solid #e0e0e0'
          }}>
            <h3>No Orders Found</h3>
            <p>No orders match the current filters.</p>
            <button 
              onClick={() => {
                setFilters({
                  status: '',
                  order_type: '',
                  business_id: '',
                  page: 1,
                  limit: 10
                });
              }}
              style={{
                background: '#FDBF50',
                color: 'white',
                border: 'none',
                padding: '6px 12px',
                borderRadius: '6px',
                cursor: 'pointer',
                fontSize: '12px',
                fontWeight: '500'
              }}
            >
              Clear Filters
            </button>
          </div>
        ) : (
          <>
            {/* Desktop Table View */}
            <table className="orders-table">
              <thead>
                <tr>
                  <th>Order ID</th>
                  <th>Business</th>
                  <th>Customer</th>
                  <th>Type</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th>Delivery Partner</th>
                  <th>System</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr key={`${order.order_system}-${order.order_id}`}>
                    <td className="order-id">{order.order_id}</td>
                    <td className="business-info">
                      <div className="business-name">{order.business_name}</div>
                      <div className="business-id">{order.business_id}</div>
                  </td>
                  <td className="customer-info">
                    <div className="customer-name">{order.customer_name}</div>
                    <div className="customer-phone">{order.customer_phone}</div>
                  </td>
                  <td className="order-type">
                    <span className={`type-badge ${order.order_type}`}>
                      {order.order_type}
                    </span>
                  </td>
                  <td className="amount">{formatCurrency(order.total_amount)}</td>
                  <td className="status">
                    <span 
                      className={`status-badge ${order.status.toLowerCase()}`}
                    >
                      {getStatusDisplay(order)}
                    </span>
                  </td>
                  <td className="delivery-partner">
                    {order.delivery_partner_name ? (
                      <div className="partner-info">
                        <div className="partner-name">{order.delivery_partner_name}</div>
                        <div className="partner-phone">{order.delivery_partner_phone}</div>
                      </div>
                    ) : (
                      <div className="no-partner">
                        <span className="no-partner-text">Not Assigned</span>
                      </div>
                    )}
                  </td>
                  <td className="system">
                    <span className={`system-badge ${order.order_system}`}>
                      {order.order_system}
                    </span>
                  </td>
                  <td className="created-date">{formatDate(order.created_at)}</td>
                  <td className="actions">
                    <div className="action-buttons">
                      <button 
                        className="details-btn"
                        onClick={() => handleOpenDetailsModal(order)}
                      >
                        View Details
                      </button>
                      <button 
                        className="status-btn"
                        onClick={() => handleOpenStatusModal(order)}
                      >
                        Update Status
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* Mobile Card View */}
          <div className="mobile-orders-container">
            {orders.map((order) => (
              <div key={`mobile-${order.order_system}-${order.order_id}`} className="mobile-order-card">
                <div className="mobile-order-header">
                  <div className="mobile-order-id">#{order.order_id}</div>
                  <span 
                    className={`mobile-status-badge ${order.status.toLowerCase()}`}
                  >
                    {getStatusDisplay(order)}
                  </span>
                </div>
                
                <div className="mobile-order-details">
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Business</div>
                    <div className="mobile-detail-value">
                      <div className="mobile-business-name">{order.business_name}</div>
                      <div className="mobile-business-id">{order.business_id}</div>
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Customer</div>
                    <div className="mobile-detail-value">
                      <div className="mobile-customer-name">{order.customer_name}</div>
                      <div className="mobile-customer-phone">{order.customer_phone}</div>
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Type</div>
                    <div className="mobile-detail-value">
                      <span className={`mobile-type-badge ${order.order_type}`}>
                        {order.order_type}
                      </span>
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Amount</div>
                    <div className="mobile-detail-value mobile-amount">
                      {formatCurrency(order.total_amount)}
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Delivery Partner</div>
                    <div className="mobile-detail-value">
                      {order.delivery_partner_name ? (
                        <div className="mobile-partner-info">
                          <div className="mobile-partner-name">{order.delivery_partner_name}</div>
                          <div className="mobile-partner-phone">{order.delivery_partner_phone}</div>
                        </div>
                      ) : (
                        <span className="mobile-no-partner">Not Assigned</span>
                      )}
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">System</div>
                    <div className="mobile-detail-value">
                      <span className={`mobile-system-badge ${order.order_system}`}>
                        {order.order_system}
                      </span>
                    </div>
                  </div>
                  
                  <div className="mobile-detail-item">
                    <div className="mobile-detail-label">Created</div>
                    <div className="mobile-detail-value mobile-created-date">
                      {formatDate(order.created_at)}
                    </div>
                  </div>
                </div>
                
                <div className="mobile-order-actions">
                  <button 
                    className="details-btn"
                    onClick={() => handleOpenDetailsModal(order)}
                  >
                    View Details
                  </button>
                  <button 
                    className="status-btn"
                    onClick={() => handleOpenStatusModal(order)}
                  >
                    Update Status
                  </button>
                </div>
              </div>
            ))}
          </div>
          </>
        )}
      </div>
      
      {/* Enhanced Status Update Modal */}
      {showStatusModal && selectedOrder && (
        <div className="modal-overlay">
          <div className="enhanced-status-modal">
            <div className="modal-header">
              <h3>Update Order Status - #{selectedOrder.order_id}</h3>
              <button 
                className="close-btn"
                onClick={() => setShowStatusModal(false)}
              >
                ×
              </button>
            </div>
            
            <div className="modal-content">
              {error && (
                <div className="error-message" style={{ marginBottom: '20px', padding: '10px', backgroundColor: '#f8d7da', color: '#721c24', borderRadius: '5px' }}>
                  {error}
                  <button onClick={() => setError(null)} style={{ float: 'right', background: 'none', border: 'none', fontSize: '16px' }}>×</button>
                </div>
              )}

              {/* Order Summary */}
              <div className="order-summary-details">
                <div className="order-details-grid">
                  <div className="order-detail-item">
                    <div className="detail-label">Customer : </div>
                    <div className="detail-value customer-name">{selectedOrder.customer_name}</div>
                  </div>
                  <div className="order-detail-item">
                    <div className="detail-label">Amount : </div>
                    <div className="detail-value amount-value">₹{selectedOrder.total_amount}</div>
                  </div>
                  <div className="order-detail-item">
                    <div className="detail-label">Order ID : </div>
                    <div className="detail-value">#{selectedOrder.order_id}</div>
                  </div>
                  <div className="order-detail-item">
                    <div className="detail-label">Business : </div>
                    <div className="detail-value">{selectedOrder.business_name}</div>
                  </div>
                  <div className="order-detail-item">
                    <div className="detail-label">Order Type : </div>
                    <div className="detail-value">{selectedOrder.order_type}</div>
                  </div>
                  <div className="order-detail-item">
                    <div className="detail-label">Current Status : </div>
                    <div className="detail-value">
                      <span className="current-status-mini-badge">{getStatusDisplay(selectedOrder)}</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Order Status Section */}
              <div className="order-status-section">
                <h3>Order Status</h3>
                <div className="current-status-display">
                  <span className="current-status-badge">{getStatusDisplay(selectedOrder)}</span>
                </div>
                <div className="status-options-grid">
                  {statusOptions.map(status => (
                    <button
                      key={status}
                      className={`status-option ${selectedStatus === status ? 'selected' : ''} ${selectedOrder.status === status ? 'current' : ''}`}
                      onClick={() => handleStatusSelection(status)}
                      disabled={selectedOrder.status === status}
                    >
                      {status.replace('_', ' ')}
                    </button>
                  ))}
                </div>
              </div>

              {/* Available Delivery Partners Section */}
              {selectedStatus === 'assigned' && (
                <div className="delivery-partners-section">
                  <h3>Available Delivery Partners</h3>
                  {loadingPartners ? (
                    <div className="loading-state">
                      <div className="loading-spinner"></div>
                      <p>Loading delivery partners...</p>
                    </div>
                  ) : deliveryPartners.length === 0 ? (
                    <div className="no-partners">
                      <p>No available delivery partners found</p>
                    </div>
                  ) : (
                    <>
                      <div className="partners-list">
                        {deliveryPartners.map((partner) => (
                          <div 
                            key={partner.provider_id} 
                            className={`partner-card ${selectedDeliveryPartner?.provider_id === partner.provider_id ? 'selected' : ''}`}
                            onClick={() => setSelectedDeliveryPartner(partner)}
                          >
                            <div className="partner-info">
                              <div className="partner-name">
                                <span className="partner-label">Name:</span>
                                <span className="partner-value">{partner.name}</span>
                              </div>
                              <div className="partner-phone">
                                <span className="partner-label">Phone:</span>
                                <span className="partner-value">{partner.phone}</span>
                              </div>
                              <div className="partner-vehicle">
                                <span className="partner-label">Vehicle:</span>
                                <span className="partner-value">
                                  <FaMotorcycle className="vehicle-icon" />
                                  {partner.vehicle_type}
                                </span>
                              </div>
                            </div>
                            {selectedDeliveryPartner?.provider_id === partner.provider_id && (
                              <div className="selected-indicator">✓</div>
                            )}
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              )}

              {/* Assignment Warning */}
              {selectedStatus === 'assigned' && !selectedDeliveryPartner && (
                <div className="assignment-warning">
                  ⚠️ Please select a delivery partner to assign this order
                </div>
              )}

              {/* Action Buttons */}
              <div className="modal-actions">
                <button 
                  className="cancel-btn"
                  onClick={() => setShowStatusModal(false)}
                  disabled={updatingStatus}
                >
                  Cancel
                </button>
                <button 
                  className="update-btn"
                  onClick={handleStatusUpdate}
                  disabled={updatingStatus || !selectedStatus || (selectedStatus === 'assigned' && !selectedDeliveryPartner)}
                >
                  {updatingStatus ? 'Updating...' : selectedStatus === 'assigned' ? 'Assign Order' : 'Update Status'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Order Details Modal */}
      {showDetailsModal && selectedOrder && (
        <div className="modal-overlay">
          <div className="order-details-modal">
            <div className="modal-header">
              <h3>Order Details - #{selectedOrder.id}</h3>
              <button 
                className="close-btn"
                onClick={() => setShowDetailsModal(false)}
              >
                ×
              </button>
            </div>
            
            <div className="modal-content">
              <div className="details-grid">
                {/* Order Information Section */}
                <div className="details-section">
                  <h4><FaClipboardList /> Order Information</h4>
                  <div className="details-row">
                    <span className="label">Order ID:</span>
                    <span className="value">{selectedOrder.id}</span>
                  </div>
                  <div className="details-row">
                    <span className="label">Order System:</span>
                    <span className={`value system-badge ${selectedOrder.order_system || 'standard'}`}>
                      {selectedOrder.order_system || 'standard'}
                    </span>
                  </div>
                  <div className="details-row">
                    <span className="label">Order Type:</span>
                    <span className={`value type-badge ${selectedOrder.order_type}`}>
                      {selectedOrder.order_type}
                    </span>
                  </div>
                  <div className="details-row">
                    <span className="label">Status:</span>
                    <span className={`value status-badge ${selectedOrder.status}`}>
                      {selectedOrder.status.toUpperCase()}
                    </span>
                  </div>
                  <div className="details-row">
                    <span className="label">Payment Status:</span>
                    <span className={`value payment-badge ${selectedOrder.payment_status}`}>
                      {selectedOrder.payment_status.toUpperCase()}
                    </span>
                  </div>
                  <div className="details-row">
                    <span className="label">Total Amount:</span>
                    <span className="value amount">₹{selectedOrder.summary?.total || 0}</span>
                  </div>
                  <div className="details-row">
                    <span className="label">Created At:</span>
                    <span className="value">{formatDate(selectedOrder.created_at)}</span>
                  </div>
                </div>

                {/* Business Information Section */}
                {selectedOrder.business_details && (
                  <div className="details-section">
                    <h4><FaStore /> Business Information</h4>
                    <div className="details-row">
                      <span className="label">Business Name:</span>
                      <span className="value">{selectedOrder.business_details.business_name}</span>
                    </div>
                    <div className="details-row">
                      <span className="label">Business ID:</span>
                      <span className="value">{selectedOrder.business_details.business_id}</span>
                    </div>
                  </div>
                )}

                {/* Customer Information Section */}
                {selectedOrder.customer && (
                  <div className="details-section">
                    <h4><FaUser /> Customer Information</h4>
                    <div className="details-row">
                      <span className="label">Customer Name:</span>
                      <span className="value">{selectedOrder.customer.display_name}</span>
                    </div>
                    <div className="details-row">
                      <span className="label">Phone:</span>
                      <span className="value">{selectedOrder.customer.phone}</span>
                    </div>
                  </div>
                )}

                {/* Delivery Partner Information Section */}
                {selectedOrder.delivery_partner && (
                  <div className="details-section">
                    <h4><FaMotorcycle /> Delivery Partner Information</h4>
                    <div className="details-row">
                      <span className="label">Partner Name:</span>
                      <span className="value">{selectedOrder.delivery_partner.name}</span>
                    </div>
                    <div className="details-row">
                      <span className="label">Phone:</span>
                      <span className="value">{selectedOrder.delivery_partner.phone}</span>
                    </div>
                  </div>
                )}

              </div>

              {/* Action Buttons */}
              <div className="modal-actions">
                <button 
                  className="close-btn-secondary"
                  onClick={() => setShowDetailsModal(false)}
                >
                  Close
                </button>
                <button 
                  className="update-status-btn"
                  onClick={() => {
                    setShowDetailsModal(false);
                    handleOpenStatusModal(selectedOrder);
                  }}
                >
                  Update Status
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default OrderManagement;
