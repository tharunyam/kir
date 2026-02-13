import React, { useState, useEffect } from 'react';
import { AdminService } from '../services/adminService';
import '../../css/admin/DeliveryPartnerDetails.css';
import { 
  FaTruck, 
  FaCheckCircle, 
  FaTimes, 
  FaTimesCircle, 
  FaSpinner,
  FaMotorcycle,
  FaBicycle,
  FaCar,
  FaStar,
  FaChartBar,
  FaMobileAlt,
  FaEnvelope,
  FaMapMarkerAlt,
  FaBox,
  FaShoppingCart,
  FaArrowLeft,
  FaRoute,
  FaMapPin
} from 'react-icons/fa';

// Google Maps integration - Fixed loading method
const GOOGLE_MAPS_API_KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || 'AIzaSyBwRQy7Fwqg218NcVmpQyOFLGy9RWdJT1s';

// Check if API key is available and set a flag
const HAS_GOOGLE_MAPS = !!(GOOGLE_MAPS_API_KEY && GOOGLE_MAPS_API_KEY !== 'YOUR_API_KEY_HERE');

// We'll load Google Maps components dynamically when needed
let GoogleMapComponents = null;

// Function to load Google Maps components
const loadGoogleMapsComponents = async () => {
  if (!HAS_GOOGLE_MAPS || GoogleMapComponents) {
    return GoogleMapComponents;
  }
  
  try {
    // Try dynamic import
    const module = await import('@react-google-maps/api');
    GoogleMapComponents = module;
    console.log('Google Maps components loaded successfully');
    return GoogleMapComponents;
  } catch (error) {
    console.warn('Google Maps library not available:', error);
    return null;
  }
};

const DeliveryPartnerDetails = ({ providerId, providerData, onBack }) => {
  const [provider, setProvider] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeOrders, setActiveOrders] = useState([]);
  const [orderHistory, setOrderHistory] = useState([]);
  const [allOrders, setAllOrders] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [ordersError, setOrdersError] = useState(null);
  const [activeTab, setActiveTab] = useState('all'); // 'all', 'active', or 'history'
  const [totalOrderCount, setTotalOrderCount] = useState(0);
  
  // Map state
  const [showMap, setShowMap] = useState(false);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [orderRoutes, setOrderRoutes] = useState({});
  const [mapCenter, setMapCenter] = useState({ lat: 13.5241, lng: 80.0057 });
  const [mapZoom, setMapZoom] = useState(12);
  const [providerLocation, setProviderLocation] = useState(null);
  const [googleMapsLoaded, setGoogleMapsLoaded] = useState(false);
 
  // Pagination states
  const [currentPage, setCurrentPage] = useState(1);
  const [ordersPerPage] = useState(12); // Show 12 orders per page (3 rows of 4 cards)

  // Load Google Maps components on component mount
  useEffect(() => {
    const initializeGoogleMaps = async () => {
      if (HAS_GOOGLE_MAPS) {
        const components = await loadGoogleMapsComponents();
        setGoogleMapsLoaded(!!components);
        console.log('Google Maps available:', !!components);
      } else {
        console.log('Google Maps not available - API key missing');
      }
    };
    
    initializeGoogleMaps();
  }, []);

  useEffect(() => {
    if (providerData) {
      // Use provided data directly
      setProvider(providerData);
      setLoading(false);
      // Fetch orders for this provider
      fetchProviderOrders();
    } else if (providerId) {
      // Fetch from API if no data provided
      fetchProviderDetails();
    }
  }, [providerId, providerData]);

  // Reset current page when tab changes
  useEffect(() => {
    setCurrentPage(1);
  }, [activeTab]);

  const fetchProviderOrders = async () => {
    try {
      setOrdersLoading(true);
      setOrdersError(null);
      
      console.log('=== STARTING ORDER FETCH ===');
      console.log('Fetching ALL orders for provider ID:', providerId);
      console.log('Provider ID type:', typeof providerId);
      console.log('AdminService available:', !!AdminService);
      console.log('getAllDeliveryPartnerOrders method available:', !!AdminService.getAllDeliveryPartnerOrders);
      
      // Fetch all orders using the comprehensive method
      console.log('Calling AdminService.getAllDeliveryPartnerOrders...');
      const ordersResponse = await AdminService.getAllDeliveryPartnerOrders(providerId);
      console.log('=== API CALL COMPLETED ===');
      
      console.log('All orders response:', ordersResponse);
      
      // Check if we have a valid response
      if (!ordersResponse) {
        console.error('No response received from getAllDeliveryPartnerOrders');
        throw new Error('No response received from API');
      }
      
      // Set the orders data with detailed logging
      const activeOrdersData = ordersResponse.active_orders || [];
      const orderHistoryData = ordersResponse.order_history || [];
      const allOrdersData = ordersResponse.combined_orders || [];
      const totalCount = ordersResponse.total_count || 0;
      
      console.log('Setting orders data:');
      console.log('- Active orders data:', activeOrdersData);
      console.log('- Order history data:', orderHistoryData);
      console.log('- All orders data:', allOrdersData);
      console.log('- Total count:', totalCount);
      
      setActiveOrders(activeOrdersData);
      setOrderHistory(orderHistoryData);
      setAllOrders(allOrdersData);
      setTotalOrderCount(totalCount);
      
      console.log(`Orders loaded successfully:`);
      console.log(`- Active orders: ${activeOrdersData.length}`);
      console.log(`- Order history: ${orderHistoryData.length}`);
      console.log(`- Total orders: ${totalCount}`);
      
      // Force a re-render check
      console.log('Current state after setting:');
      console.log('- activeOrders state will be:', activeOrdersData);
      console.log('- orderHistory state will be:', orderHistoryData);
      console.log('- allOrders state will be:', allOrdersData);
      
    } catch (err) {
      console.error('Failed to load provider orders:', err);
      setOrdersError(`Failed to load orders: ${err.message}`);
      
      // Use mock data as fallback for testing
      const mockActiveOrders = [
        {
          order_id: 'ORD001',
          customer_name: 'John Doe',
          business_name: 'Pizza Palace',
          total_amount: 450,
          status: 'out_for_delivery',
          created_at: '2025-10-13T12:15:00Z',
          order_system: 'standard',
          order_type: 'active',
          customer_phone: '9876543210',
          delivery_charges: 25,
          estimated_delivery_time: '25-30 minutes'
        },
        {
          order_id: 'ORD003',
          customer_name: 'Mike Wilson',
          business_name: 'Coffee Corner',
          total_amount: 180,
          status: 'confirmed',
          created_at: '2025-10-13T13:45:00Z',
          order_system: 'grocery',
          order_type: 'active',
          customer_phone: '9123456789',
          delivery_charges: 15,
          estimated_delivery_time: '20-25 minutes'
        }
      ];
      
      const mockHistoryOrders = [
        {
          order_id: 'ORD002',
          customer_name: 'Jane Smith',
          business_name: 'Burger Hub',
          total_amount: 320,
          status: 'delivered',
          created_at: '2025-10-12T14:30:00Z',
          order_system: 'standard',
          order_type: 'completed',
          customer_phone: '9555666777',
          delivery_charges: 20,
          estimated_delivery_time: '30-35 minutes'
        },
        {
          order_id: 'ORD004',
          customer_name: 'Sarah Johnson',
          business_name: 'Fresh Mart',
          total_amount: 275,
          status: 'cancelled',
          created_at: '2025-10-11T16:20:00Z',
          order_system: 'grocery',
          order_type: 'completed',
          customer_phone: '9888777666',
          delivery_charges: 18,
          estimated_delivery_time: 'N/A'
        }
      ];
      
      const mockAllOrders = [...mockActiveOrders, ...mockHistoryOrders];
      
      setActiveOrders(mockActiveOrders);
      setOrderHistory(mockHistoryOrders);
      setAllOrders(mockAllOrders);
      setTotalOrderCount(mockAllOrders.length);
      console.log('Using fallback mock data due to API error');
    } finally {
      setOrdersLoading(false);
    }
  };

  const fetchProviderDetails = async () => {
    try {
      setLoading(true);
      setError(null);
      
      // Fetch real data from admin API
      const response = await AdminService.getDeliveryProviderDetails(providerId);
      
      if (response && response.success && response.provider) {
        setProvider(response.provider);
      } else if (response && response.provider) {
        // Handle case where API returns provider data without success flag
        setProvider(response.provider);
      } else {
        throw new Error(response?.message || 'Failed to fetch provider details');
      }
      
      // Also fetch orders after getting provider details
      await fetchProviderOrders();
    } catch (err) {
      console.error('Failed to load provider details:', err);
      setError(err.message || 'Failed to load provider details');
      
      // Fallback to mock data if API fails
      const mockProvider = {
        provider_id: providerId,
        name: "Mike Wilson",
        phone: "+1234567890",
        email: "mike@example.com",
        delivery_phone: "+1234567890",
        vehicle_type: "motorcycle",
        registered_at: "2025-08-15T10:30:00Z",
        total_deliveries: 156,
        completed_deliveries: 142,
        status: "Available",
        current_location: "Sri City, Andhra Pradesh",
        rating: 4.8
      };
      
      setProvider(mockProvider);
      console.warn('Using fallback mock data due to API error');
    } finally {
      setLoading(false);
    }
  };

  const getStatusColor = (status) => {
    const colors = {
      available: '#F55D00',
      busy: '#FDBF50',
      offline: '#2A2C41'
    };
    return colors[status?.toLowerCase()] || '#2A2C41';
  };

  const getVehicleIcon = (vehicleType) => {
    const icons = {
      motorcycle: <FaMotorcycle />,
      bicycle: <FaBicycle />,
      bike: <FaBicycle />,
      car: <FaCar />
    };
    return icons[vehicleType?.toLowerCase()] || <FaCar />;
  };

  const formatDate = (dateString) => {
    return AdminService.formatDate(dateString);
  };

  // Helper function to validate and normalize coordinates
  const validateCoordinates = (lat, lng) => {
    // Default coordinates (Sri City area)
    const defaultLat = 13.5241;
    const defaultLng = 80.0057;
    
    // Check if coordinates are valid numbers
    const validLat = typeof lat === 'number' && !isNaN(lat) && lat >= -90 && lat <= 90 ? lat : defaultLat;
    const validLng = typeof lng === 'number' && !isNaN(lng) && lng >= -180 && lng <= 180 ? lng : defaultLng;
    
    return { lat: validLat, lng: validLng };
  };

  // Map helper functions
  const generateOrderRoute = (order, providerLoc) => {
    // Generate realistic route from provider location to order destination
    const baseLat = providerLoc?.lat || 13.5241;
    const baseLng = providerLoc?.lng || 80.0057;
    
    // Generate random order location within 5km radius
    const angle = Math.random() * 2 * Math.PI;
    const distance = 0.02 + Math.random() * 0.03; // 2-5 km radius
    
    const orderLat = baseLat + Math.cos(angle) * distance;
    const orderLng = baseLng + Math.sin(angle) * distance;
    
    // Create route with waypoints for realistic path
    const route = [
      { lat: baseLat, lng: baseLng }, // Start: Provider location
      { lat: baseLat + (orderLat - baseLat) * 0.3, lng: baseLng + (orderLng - baseLng) * 0.3 }, // Waypoint 1
      { lat: baseLat + (orderLat - baseLat) * 0.6, lng: baseLng + (orderLng - baseLng) * 0.6 }, // Waypoint 2
      { lat: orderLat, lng: orderLng } // End: Order location
    ];
    
    return {
      route,
      orderLocation: { lat: orderLat, lng: orderLng },
      distance: calculateRouteDistance(route),
      estimatedTime: Math.round(Math.random() * 30 + 15) // 15-45 minutes
    };
  };

  const calculateRouteDistance = (route) => {
    let totalDistance = 0;
    for (let i = 1; i < route.length; i++) {
      const R = 6371; // Earth's radius in km
      const dLat = (route[i].lat - route[i-1].lat) * Math.PI / 180;
      const dLon = (route[i].lng - route[i-1].lng) * Math.PI / 180;
      const a = Math.sin(dLat/2) * Math.sin(dLat/2) +
                Math.cos(route[i-1].lat * Math.PI / 180) * Math.cos(route[i].lat * Math.PI / 180) *
                Math.sin(dLon/2) * Math.sin(dLon/2);
      const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
      totalDistance += R * c;
    }
    return totalDistance.toFixed(1);
  };

  const handleOrderTrack = (order) => {
    setSelectedOrder(order);
    
    // Generate or retrieve route for this order
    if (!orderRoutes[order.order_id]) {
      const routeData = generateOrderRoute(order, providerLocation);
      setOrderRoutes(prev => ({
        ...prev,
        [order.order_id]: routeData
      }));
    }
    
    // Center map on order route
    const route = orderRoutes[order.order_id]?.route || generateOrderRoute(order, providerLocation).route;
    if (route.length > 0) {
      setMapCenter(route[Math.floor(route.length / 2)]); // Center on middle of route
      setMapZoom(14);
    }
    
    setShowMap(true);
  };

  const initializeProviderLocation = () => {
    // Set provider's current location (mock data for demo)
    const mockLocation = {
      lat: 13.5241 + (Math.random() - 0.5) * 0.1,
      lng: 80.0057 + (Math.random() - 0.5) * 0.1
    };
    setProviderLocation(mockLocation);
    setMapCenter(mockLocation);
  };

  // Initialize provider location when provider data is loaded
  useEffect(() => {
    if (provider && !providerLocation) {
      initializeProviderLocation();
    }
  }, [provider]);

  // Map Component
  const MapView = () => {
    if (!googleMapsLoaded || !GoogleMapComponents) {
      return (
        <div className="map-unavailable">
          <div className="map-error-card">
            <FaMapMarkerAlt className="map-error-icon" />
            <h3>Loading Map...</h3>
            <p>Please wait while Google Maps is being loaded.</p>
            <div className="loading-spinner-small"></div>
          </div>
        </div>
      );
    }

    const { LoadScript, GoogleMap, Marker, InfoWindow, Polyline } = GoogleMapComponents;
    const mapContainerStyle = {
      width: '100%',
      height: '500px',
      borderRadius: '12px'
    };

    // Custom Google Maps configuration
    const googleMapsConfig = {
      googleMapsApiKey: GOOGLE_MAPS_API_KEY,
      loading: 'async',
      libraries: ['places', 'geometry'],
      onError: (error) => {
        console.error('Google Maps loading error:', error);
        setError('Failed to load Google Maps. Please check your API key.');
      }
    };

    return (
      <div className="partner-map-container">
        <div className="map-header">
          <h4>Order Tracking Map</h4>
          <div className="map-controls">
            <button onClick={() => setShowMap(false)} className="close-map-btn">
              <FaTimes /> Close Map
            </button>
          </div>
        </div>
        
        <LoadScript {...googleMapsConfig}>
          <GoogleMap
            mapContainerStyle={mapContainerStyle}
            zoom={mapZoom}
            center={mapCenter}
            options={{
              gestureHandling: 'cooperative',
              zoomControl: true,
              mapTypeControl: false,
              streetViewControl: false,
              fullscreenControl: false
            }}
            onLoad={() => {
              console.log('Google Map loaded successfully');
            }}
            onUnmount={() => {
              console.log('Google Map unmounted');
            }}
          >
            {/* Provider Location Marker */}
            {providerLocation && (
              <Marker
                position={validateCoordinates(providerLocation.lat, providerLocation.lng)}
                icon={{
                  url: 'https://maps.google.com/mapfiles/ms/icons/green-dot.png',
                  scaledSize: window.google && window.google.maps ? 
                    new window.google.maps.Size(40, 40) : { width: 40, height: 40 },
                  labelOrigin: window.google && window.google.maps ? 
                    new window.google.maps.Point(20, -10) : { x: 20, y: -10 }
                }}
                label={{
                  text: provider?.name?.split(' ')[0] || 'Provider',
                  color: '#333',
                  fontSize: '12px',
                  fontWeight: 'bold'
                }}
              />
            )}

            {/* Selected Order Route */}
            {selectedOrder && orderRoutes[selectedOrder.order_id] && (
              <>
                {/* Route Polyline */}
                <Polyline
                  path={orderRoutes[selectedOrder.order_id].route}
                  options={{
                    strokeColor: '#F55D00',
                    strokeOpacity: 0.8,
                    strokeWeight: 4,
                    geodesic: true
                  }}
                />

                {/* Order Location Marker */}
                <Marker
                  position={validateCoordinates(
                    orderRoutes[selectedOrder.order_id].orderLocation.lat,
                    orderRoutes[selectedOrder.order_id].orderLocation.lng
                  )}
                  icon={{
                    url: 'https://maps.google.com/mapfiles/ms/icons/blue-dot.png',
                    scaledSize: window.google && window.google.maps ? 
                      new window.google.maps.Size(35, 35) : { width: 35, height: 35 },
                    labelOrigin: window.google && window.google.maps ? 
                      new window.google.maps.Point(17, -8) : { x: 17, y: -8 }
                  }}
                  label={{
                    text: selectedOrder.order_id,
                    color: '#fff',
                    fontSize: '10px',
                    fontWeight: 'bold'
                  }}
                />

                {/* Order InfoWindow */}
                <InfoWindow
                  position={validateCoordinates(
                    orderRoutes[selectedOrder.order_id].orderLocation.lat,
                    orderRoutes[selectedOrder.order_id].orderLocation.lng
                  )}
                  onCloseClick={() => setSelectedOrder(null)}
                >
                  <div className="order-map-info">
                    <h5>Order {selectedOrder.order_id}</h5>
                    <p><strong>Customer:</strong> {selectedOrder.customer_name}</p>
                    <p><strong>Business:</strong> {selectedOrder.business_name}</p>
                    <p><strong>Status:</strong> <span className={`status-badge status-${selectedOrder.status?.toLowerCase().replace(/[^a-z0-9]/g, '-')}`}>{selectedOrder.status}</span></p>
                    <p><strong>Distance:</strong> {orderRoutes[selectedOrder.order_id].distance} km</p>
                    <p><strong>Est. Time:</strong> {orderRoutes[selectedOrder.order_id].estimatedTime} mins</p>
                    <p><strong>Amount:</strong> ₹{selectedOrder.total_amount}</p>
                  </div>
                </InfoWindow>
              </>
            )}

            {/* Provider InfoWindow */}
            {providerLocation && (
              <InfoWindow
                position={validateCoordinates(providerLocation.lat, providerLocation.lng)}
                onCloseClick={() => {}}
              >
                <div className="provider-map-info">
                  <h5>{provider?.name}</h5>
                  <p><strong>Status:</strong> {provider?.status}</p>
                  <p><strong>Vehicle:</strong> {provider?.vehicle_type}</p>
                  <p><strong>Phone:</strong> {provider?.phone}</p>
                  <p><strong>Completed:</strong> {provider?.completed_deliveries || 0} deliveries</p>
                </div>
              </InfoWindow>
            )}
          </GoogleMap>
        </LoadScript>
      </div>
    );
  };

  if (loading) {
    return (
      <div className="delivery-partner-details-loading">
        <div className="loading-spinner"></div>
        <p>Loading delivery partner details...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="delivery-partner-details-error">
        <div className="error-content">
          <FaTimesCircle className="error-icon" />
          <h3>Error Loading Details</h3>
          <p>{error}</p>
          <button className="back-btn" onClick={onBack}>
            <FaArrowLeft /> Back to Fleet
          </button>
        </div>
      </div>
    );
  }

  if (!provider) {
    return (
      <div className="delivery-partner-details-error">
        <div className="error-content">
          <FaTimesCircle className="error-icon" />
          <h3>Provider Not Found</h3>
          <p>The requested delivery partner could not be found.</p>
          <button className="back-btn" onClick={onBack}>
            <FaArrowLeft /> Back to Fleet
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="delivery-partner-details">
      {/* Header */}
      <div className="details-header">
        <h2>Delivery Partner Details</h2>
        <button className="back-btn" onClick={onBack}>
          <FaArrowLeft /> Back to Fleet
        </button>
      </div>

      {/* Map View */}
      {showMap && <MapView />}

      {/* Details Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '16px', marginBottom: '20px' }}>
        {/* Personal Information */}
        <div style={{ background: 'white', padding: '16px', borderRadius: '10px', border: '1px solid rgba(42, 44, 65, 0.08)' }}>
          <h4 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: '600', color: '#2A2C41' }}>Personal Information</h4>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px' }}>
              <span style={{ color: '#6c757d' }}>Name:</span>
              <span style={{ fontWeight: '600', color: '#2A2C41' }}>{provider.name}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px' }}>
              <span style={{ color: '#6c757d' }}>Delivery Phone:</span>
              <span style={{ fontWeight: '600', color: '#2A2C41' }}>{provider.delivery_phone}</span>
            </div>
          </div>
        </div>

        {/* Vehicle Information */}
        <div style={{ background: 'white', padding: '16px', borderRadius: '10px', border: '1px solid rgba(42, 44, 65, 0.08)' }}>
          <h4 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: '600', color: '#2A2C41' }}>Vehicle & Status</h4>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', alignItems: 'center' }}>
              <span style={{ color: '#6c757d' }}>Vehicle Type:</span>
              <span style={{ fontWeight: '600', color: '#2A2C41', display: 'flex', alignItems: 'center', gap: '6px' }}>
                {getVehicleIcon(provider.vehicle_type)} {provider.vehicle_type}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', alignItems: 'center' }}>
              <span style={{ color: '#6c757d' }}>Status:</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <span style={{
                  width: '8px',
                  height: '8px',
                  borderRadius: '50%',
                  backgroundColor: getStatusColor(provider.status)
                }}></span>
                <span style={{ fontWeight: '600', color: provider.status === 'Available' ? '#10b981' : '#F55D00' }}>{provider.status}</span>
              </span>
            </div>
          </div>
        </div>

        {/* Provider Details */}
        <div style={{ background: 'white', padding: '16px', borderRadius: '10px', border: '1px solid rgba(42, 44, 65, 0.08)' }}>
          <h4 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: '600', color: '#2A2C41' }}>Provider Details</h4>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px' }}>
              <span style={{ color: '#6c757d' }}>Provider ID:</span>
              <span style={{ fontWeight: '600', color: '#2A2C41' }}>{provider.provider_id}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px' }}>
              <span style={{ color: '#6c757d' }}>Registered On:</span>
              <span style={{ fontWeight: '600', color: '#2A2C41' }}>{formatDate(provider.registered_at)}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Orders Information */}
      <div className="detail-section orders-section">
          <div className="orders-header">
            <h4>Orders ({totalOrderCount} total deliveries)</h4>
            <div className="orders-tabs">
              <button 
                className={`tab-btn ${activeTab === 'all' ? 'active' : ''}`}
                onClick={() => setActiveTab('all')}
              >
                All Orders ({totalOrderCount})
              </button>
              <button 
                className={`tab-btn ${activeTab === 'active' ? 'active' : ''}`}
                onClick={() => setActiveTab('active')}
              >
                Active Orders ({activeOrders.length})
              </button>
              <button 
                className={`tab-btn ${activeTab === 'history' ? 'active' : ''}`}
                onClick={() => setActiveTab('history')}
              >
                Order History ({orderHistory.length})
              </button>
            </div>
          </div>
          
          {ordersLoading ? (
            <div className="orders-loading">
              <div className="loading-spinner"></div>
              <p>Loading orders...</p>
            </div>
          ) : ordersError ? (
            <div className="orders-error">
              <p>{ordersError}</p>
            </div>
          ) : (
            <div className="orders-content">
              {(() => {
                console.log('Rendering orders content. Current state:');
                console.log('- activeTab:', activeTab);
                console.log('- activeOrders:', activeOrders);
                console.log('- orderHistory:', orderHistory);
                console.log('- allOrders:', allOrders);
                console.log('- totalOrderCount:', totalOrderCount);
                
                const renderOrdersList = (orders, emptyMessage) => {
                  console.log(`Rendering orders list with ${orders.length} orders:`, orders);
                  
                  if (orders.length === 0) {
                    console.log('No orders to display, showing empty message:', emptyMessage);
                    return (
                      <div className="no-orders">
                        <p>{emptyMessage}</p>
                      </div>
                    );
                  }

                  // Pagination logic
                  const totalPages = Math.ceil(orders.length / ordersPerPage);
                  const startIndex = (currentPage - 1) * ordersPerPage;
                  const endIndex = startIndex + ordersPerPage;
                  const currentOrders = orders.slice(startIndex, endIndex);
                  
                  return (
                    <>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '12px' }}>
                        {currentOrders.map((order) => (
                        <div key={order.order_id} style={{
                          background: 'white',
                          borderRadius: '10px',
                          padding: '14px',
                          border: '1px solid rgba(42, 44, 65, 0.08)',
                          boxShadow: '0 2px 6px rgba(42, 44, 65, 0.04)',
                          transition: 'all 0.2s ease'
                        }}>
                          {/* Order Header */}
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px', paddingBottom: '10px', borderBottom: '1px solid rgba(42, 44, 65, 0.06)' }}>
                            <div>
                              <div style={{ fontSize: '11px', color: '#6c757d', marginBottom: '2px' }}>ORDER ID</div>
                              <div style={{ fontSize: '14px', fontWeight: '700', color: '#2A2C41' }}>#{order.order_id}</div>
                            </div>
                            <span style={{
                              padding: '4px 10px',
                              borderRadius: '6px',
                              fontSize: '11px',
                              fontWeight: '600',
                              backgroundColor: order.status === 'DELIVERED' ? 'rgba(16, 185, 129, 0.1)' : 'rgba(245, 93, 0, 0.1)',
                              color: order.status === 'DELIVERED' ? '#10b981' : '#F55D00'
                            }}>
                              {order.status || 'N/A'}
                            </span>
                          </div>
                          
                          {/* Order Details */}
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginBottom: '10px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                              <span style={{ color: '#6c757d' }}>Amount:</span>
                              <span style={{ fontWeight: '600', color: '#2A2C41' }}>₹{order.total_amount || 0}</span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                              <span style={{ color: '#6c757d' }}>Customer:</span>
                              <span style={{ fontWeight: '500', color: '#2A2C41', textAlign: 'right', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '150px' }}>{order.customer_name || 'N/A'}</span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                              <span style={{ color: '#6c757d' }}>Business:</span>
                              <span style={{ fontWeight: '500', color: '#2A2C41', textAlign: 'right', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '150px' }}>{order.business_name || 'N/A'}</span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                              <span style={{ color: '#6c757d' }}>Date:</span>
                              <span style={{ fontWeight: '500', color: '#2A2C41' }}>{formatDate(order.created_at)}</span>
                            </div>
                          </div>

                          {/* Track Button */}
                          <button 
                            onClick={() => handleOrderTrack(order)}
                            style={{
                              width: '100%',
                              padding: '8px',
                              background: '#F55D00',
                              color: 'white',
                              border: 'none',
                              borderRadius: '6px',
                              fontSize: '12px',
                              fontWeight: '500',
                              cursor: 'pointer',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              gap: '6px',
                              transition: 'all 0.2s ease'
                            }}
                            onMouseEnter={(e) => e.currentTarget.style.background = '#2A2C41'}
                            onMouseLeave={(e) => e.currentTarget.style.background = '#F55D00'}
                          >
                            <FaRoute /> Track
                          </button>
                        </div>
                        ))}
                      </div>
                      
                      {/* Pagination Controls */}
                      {totalPages > 1 && (
                        <div className="pagination-container">
                          <div className="pagination-simple">
                            <button 
                              className="pagination-arrow"
                              onClick={() => {
                                setCurrentPage(prev => Math.max(prev - 1, 1));
                              }}
                              disabled={currentPage === 1}
                            >
                              ‹
                            </button>
                            
                            <span className="pagination-current">{currentPage}</span>
                            <span className="pagination-of">of {totalPages}</span>
                            
                            <button 
                              className="pagination-arrow"
                              onClick={() => {
                                setCurrentPage(prev => Math.min(prev + 1, totalPages));
                              }}
                              disabled={currentPage === totalPages}
                            >
                              ›
                            </button>
                          </div>
                        </div>
                      )}
                    </>
                  );
                };
                
                if (activeTab === 'all') {
                  return renderOrdersList(allOrders, 'No orders found for this delivery partner.');
                } else if (activeTab === 'active') {
                  return renderOrdersList(activeOrders, 'No active orders found.');
                } else {
                  return renderOrdersList(orderHistory, 'No order history found.');
                }
              })()}
            </div>
          )}
      </div>
    </div>
  );
};

export default DeliveryPartnerDetails;
