import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from '../ui/card';
import { Badge } from '../ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { toast } from 'sonner';
import { useConfirm } from '../ui/ConfirmDialog';
import {
  ArrowLeft,
  Search,
  Eye,
  Box,
  Video,
  Camera,
  Filter,
  Grid3X3,
  List,
  UtensilsCrossed,
  Sparkles,
  Trash2
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL?.replace(/\/$/, '') || 'http://localhost:8000';
const API = `${BACKEND_URL}/api`;

const PAGE_SIZE = 40; // Fixed page size as requested

const CATEGORIES = [
  { value: 'all', label: 'All Categories' },
  { value: 'starters', label: 'Starters' },
  { value: 'main_course', label: 'Main Course' },
  { value: 'desserts', label: 'Desserts' },
  { value: 'drinks', label: 'Drinks' }
];

const SORT_OPTIONS = [
  { value: 'name_asc', label: 'Name A-Z' },
  { value: 'name_desc', label: 'Name Z-A' },
  { value: 'category_asc', label: 'Category A-Z' },
  { value: 'newest', label: 'Newest First' },
  { value: 'oldest', label: 'Oldest First' }
];

const resolveMediaUrl = (url) => {
  if (!url) return '';
  if (url.startsWith('/uploads/')) {
    return `${BACKEND_URL}${url}`;
  }
  return url;
};

export default function FoodLibrary() {
  const navigate = useNavigate();
  const { confirmDialog, ConfirmDialogUI } = useConfirm();

  const [libraryItems, setLibraryItems] = useState([]);
  const [customItems, setCustomItems] = useState([]);
  const [isShowingAdded, setIsShowingAdded] = useState(false);

  const [filteredItems, setFilteredItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [sortBy, setSortBy] = useState('name_asc');
  const [viewMode, setViewMode] = useState('grid'); // grid or list
  const [previewItem, setPreviewItem] = useState(null);
  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const [modelViewerReady, setModelViewerReady] = useState(false);
  const [selectedTags, setSelectedTags] = useState([]); // multi-select tags
  const [page, setPage] = useState(1);

  useEffect(() => {
    fetchLibraryItems();
  }, []);

  useEffect(() => {
    filterItems();
  }, [libraryItems, customItems, isShowingAdded, searchTerm, selectedCategory, sortBy, selectedTags]);

  // Load model-viewer script when needed
  useEffect(() => {
    if (isPreviewOpen && !modelViewerReady) {
      const existing = document.querySelector('script[data-model-viewer]');
      if (!existing) {
        const script = document.createElement('script');
        script.src = 'https://unpkg.com/@google/model-viewer/dist/model-viewer.min.js';
        script.async = true;
        script.setAttribute('data-model-viewer', 'true');
        script.type = 'module';
        script.onload = () => {
          console.log('Model viewer script loaded successfully');
          setModelViewerReady(true);
        };
        script.onerror = (error) => {
          console.error('Failed to load model viewer script:', error);
          toast.error('Failed to load 3D viewer. Please try again later.');
        };
        document.head.appendChild(script);

        return () => {
          if (document.head.contains(script)) {
            document.head.removeChild(script);
          }
        };
      } else {
        setModelViewerReady(true);
      }
    }
  }, [isPreviewOpen, modelViewerReady]);

  const fetchLibraryItems = async () => {
    try {
      const response = await axios.get(`${API}/food-library`);
      setLibraryItems(response.data);
    } catch (error) {
      console.error('Error fetching library items:', error);
      toast.error('Failed to load food library');
    } finally {
      setLoading(false);
    }
  };

  const fetchCustomItems = async () => {
    try {
      const token = localStorage.getItem('token');
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const response = await axios.get(`${API}/food-library/custom`, { headers });
      setCustomItems(response.data || []);
      return response.data || [];
    } catch (error) {
      console.error('Error fetching custom items:', error);
      toast.error('Failed to load custom added items');
      return [];
    }
  };

  const toggleLibraryView = async () => {
    if (!isShowingAdded) {
      // Switching to 'Added' view
      await fetchCustomItems();
      setIsShowingAdded(true);
      setPage(1);
    } else {
      // Switching to 'Default' view
      setIsShowingAdded(false);
      setPage(1);
    }
  };

  const handleDeleteCustomItem = async (e, item) => {
    e.stopPropagation();
    const confirmed = await confirmDialog({
      title: `Delete "${item.name}"?`,
      message: 'Are you sure you want to delete this custom item? This will remove it from your menu and library.',
      confirmLabel: 'Delete',
      variant: 'destructive',
    });

    if (confirmed) {
      try {
        const token = localStorage.getItem('token');
        const headers = token ? { Authorization: `Bearer ${token}` } : {};
        await axios.delete(`${API}/food-library/custom/${item.id}`, { headers });
        toast.success(`"${item.name}" deleted successfully!`);
        setCustomItems(prev => prev.filter(i => i.id !== item.id));
      } catch (error) {
        console.error('Error deleting custom item:', error);
        toast.error(error.response?.data?.detail || 'Failed to delete custom item');
      }
    }
  };

  const getAllTags = () => {
    const activeList = isShowingAdded ? customItems : libraryItems;
    const tagSet = new Set();
    for (const item of activeList) {
      if (Array.isArray(item.tags)) {
        item.tags.forEach(t => {
          const trimmed = String(t || '').trim();
          if (trimmed) tagSet.add(trimmed);
        });
      }
    }
    return Array.from(tagSet).sort((a, b) => a.localeCompare(b));
  };

  const filterItems = () => {
    const activeList = isShowingAdded ? customItems : libraryItems;
    let filtered = [...activeList];

    // Search filter
    if (searchTerm) {
      filtered = filtered.filter(item =>
        item.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (Array.isArray(item.tags) && item.tags.some(tag => tag.toLowerCase().includes(searchTerm.toLowerCase())))
      );
    }

    // Category filter
    if (selectedCategory && selectedCategory !== 'all') {
      filtered = filtered.filter(item => item.category === selectedCategory);
    }

    // Tag filter (must include all selected tags)
    if (selectedTags.length > 0) {
      filtered = filtered.filter(item =>
        Array.isArray(item.tags) && selectedTags.every(t => item.tags.includes(t))
      );
    }

    // Sort items
    filtered.sort((a, b) => {
      switch (sortBy) {
        case 'name_asc':
          return (a.name || '').localeCompare(b.name || '');
        case 'name_desc':
          return (b.name || '').localeCompare(a.name || '');
        case 'category_asc':
          return (a.category || '').localeCompare(b.category || '');
        case 'newest':
          return new Date(b.created_at || 0) - new Date(a.created_at || 0);
        case 'oldest':
          return new Date(a.created_at || 0) - new Date(b.created_at || 0);
        default:
          return 0;
      }
    });

    setFilteredItems(filtered);
    setPage(1); // reset page when filters change
  };

  const handlePreview = (item) => {
    setPreviewItem(item);
    setIsPreviewOpen(true);
  };

  const getPreviewIcon = (type) => {
    return Box;
  };

  const handleChangePage = (nextPage) => {
    setPage(nextPage);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-background dark:via-background dark:to-muted flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-orange-600 mx-auto mb-4"></div>
          <p className="text-gray-600 dark:text-muted-foreground">Loading food library...</p>
        </div>
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(filteredItems.length / PAGE_SIZE));
  const start = (page - 1) * PAGE_SIZE;
  const end = start + PAGE_SIZE;
  const pageItems = filteredItems.slice(start, end);

  return (
    <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-background dark:via-background dark:to-muted">
      <ConfirmDialogUI />

      {/* Header */}
      <div className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-b border-orange-100 dark:border-border sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row sm:items-center py-4 sm:py-6 gap-3 justify-between">
            <div className="flex items-center">
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/dashboard')}
                className="self-start mr-4 border-orange-200 dark:border-border text-orange-700 dark:text-orange-400 hover:bg-orange-50 dark:hover:bg-orange-950/20"
              >
                <ArrowLeft className="w-4 h-4 mr-2" />
                Back to Dashboard
              </Button>
              <div className="flex items-center">
                <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-purple-500 rounded-lg flex items-center justify-center sm:mr-4 mr-2">
                  <UtensilsCrossed className="w-6 h-6 text-white" />
                </div>
                <div>
                  <h1 className="text-xl sm:text-2xl font-bold bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent">
                    Food Library
                  </h1>
                  <p className="text-gray-600 dark:text-muted-foreground">
                    {isShowingAdded 
                      ? "Custom uploaded items and models for your restaurant" 
                      : "Explore 2D, 3D and 360° previews for your menu"}
                  </p>
                </div>
              </div>
            </div>

            {/* Added / Default Toggle Button */}
            <Button
              onClick={toggleLibraryView}
              className={isShowingAdded 
                ? "bg-blue-600 hover:bg-blue-700 text-white shadow-sm font-semibold text-sm self-start sm:self-auto" 
                : "bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 text-white shadow-sm font-semibold text-sm self-start sm:self-auto"
              }
            >
              {isShowingAdded ? (
                <>
                  <UtensilsCrossed className="w-4 h-4 mr-2" />
                  Default
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4 mr-2" />
                  Added
                </>
              )}
            </Button>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Filters */}
        <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border mb-8">
          <CardContent className="p-6">
            <div className="flex flex-col lg:flex-row gap-4">
              {/* Search */}
              <div className="flex-1">
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-4 h-4" />
                  <Input
                    placeholder={isShowingAdded ? "Search your custom added items..." : "Search food items or tags..."}
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    className="pl-10 border-gray-200 focus:border-orange-500 focus:ring-orange-500"
                  />
                </div>
              </div>

              {/* Category Filter */}
              <div className="min-w-48">
                <Select value={selectedCategory} onValueChange={setSelectedCategory}>
                  <SelectTrigger className="border-gray-200 focus:border-orange-500 focus:ring-orange-500">
                    <SelectValue placeholder="Filter by category" />
                  </SelectTrigger>
                  <SelectContent>
                    {CATEGORIES.map((category) => (
                      <SelectItem key={category.value} value={category.value}>
                        {category.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {/* Sort Filter */}
              <div className="min-w-48">
                <Select value={sortBy} onValueChange={setSortBy}>
                  <SelectTrigger className="border-gray-200 focus:border-orange-500 focus:ring-orange-500">
                    <SelectValue placeholder="Sort by" />
                  </SelectTrigger>
                  <SelectContent>
                    {SORT_OPTIONS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {/* View Mode Toggle */}
              <div className="flex border border-gray-200 rounded-lg overflow-hidden">
                <Button
                  variant={viewMode === 'grid' ? 'default' : 'ghost'}
                  size="sm"
                  onClick={() => setViewMode('grid')}
                  className="rounded-none"
                >
                  <Grid3X3 className="w-4 h-4" />
                </Button>
                <Button
                  variant={viewMode === 'list' ? 'default' : 'ghost'}
                  size="sm"
                  onClick={() => setViewMode('list')}
                  className="rounded-none"
                >
                  <List className="w-4 h-4" />
                </Button>
              </div>
            </div>

            {/* Tag selector pane */}
            {getAllTags().length > 0 && (
              <div className="mt-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm text-gray-700">Tags</span>
                  {selectedTags.length > 0 && (
                    <Button variant="ghost" size="sm" onClick={() => setSelectedTags([])}>Clear</Button>
                  )}
                </div>
                <div className="flex gap-2 overflow-x-auto py-1">
                  {getAllTags().map(tag => {
                    const active = selectedTags.includes(tag);
                    return (
                      <button
                        key={tag}
                        type="button"
                        onClick={() => {
                          setSelectedTags((prev) => active ? prev.filter(t => t !== tag) : [...prev, tag]);
                        }}
                        className={`px-3 py-1 rounded-full text-sm border ${active ? 'bg-orange-100 border-orange-300 text-orange-800' : 'bg-white border-gray-200 text-gray-700'} whitespace-nowrap`}
                      >
                        {tag}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Results Header */}
        <div className="flex justify-between items-center mb-6">
          <div>
            <h2 className="text-xl font-semibold text-gray-900">
              {isShowingAdded ? `Custom Added Items (${filteredItems.length})` : `Library Items (${filteredItems.length})`}
            </h2>
            <p className="text-gray-600">
              {isShowingAdded 
                ? "Only your uploaded and generated models, videos, and images" 
                : (searchTerm || selectedCategory !== 'all' || selectedTags.length > 0 ? 'Filtered results' : 'All available food models and videos')}
            </p>
          </div>
        </div>

        {/* Library Items */}
        {pageItems.length === 0 ? (
          <Card className="bg-white/80 backdrop-blur-sm border-orange-100">
            <CardContent className="p-12 text-center">
              <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                {isShowingAdded ? <Sparkles className="w-8 h-8 text-orange-500" /> : <Filter className="w-8 h-8 text-gray-400" />}
              </div>
              <h3 className="text-lg font-semibold text-gray-900 mb-2">
                {isShowingAdded ? "No custom added items yet" : "No items found"}
              </h3>
              <p className="text-gray-600 mb-6">
                {isShowingAdded 
                  ? "Items created via Custom Upload in your menu management will appear here." 
                  : "Try adjusting your search terms or filters"}
              </p>
              {isShowingAdded ? (
                <Button
                  onClick={() => navigate('/dashboard')}
                  className="bg-gradient-to-r from-orange-500 to-amber-500 text-white"
                >
                  Go to Menu Management
                </Button>
              ) : (
                <Button
                  variant="outline"
                  onClick={() => {
                    setSearchTerm('');
                    setSelectedCategory('all');
                    setSortBy('name_asc');
                    setSelectedTags([]);
                  }}
                >
                  Clear Filters
                </Button>
              )}
            </CardContent>
          </Card>
        ) : (
          <div className={viewMode === 'grid'
            ? 'grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6'
            : 'space-y-4'
          }>
            {pageItems.map((item) => {
              const PreviewIcon = getPreviewIcon(item.preview_type);
              const imgSrc = resolveMediaUrl(item.thumbnail_url || (item.preview_type === '2d_image' ? (item.image_url || item.preview_url) : item.image_url));

              if (viewMode === 'list') {
                return (
                  <Card key={item.id} className="bg-white/80 backdrop-blur-sm border-orange-100 hover:shadow-lg transition-all duration-200">
                    <CardContent className="p-6">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-4 flex-1">
                          <div className="w-16 h-16 rounded-md overflow-hidden bg-gradient-to-b from-neutral-900 to-black flex-shrink-0 relative flex items-center justify-center">
                            {imgSrc && (
                              <img
                                src={imgSrc}
                                alt={item.name}
                                className="w-full h-full object-contain p-1"
                                onError={(e) => {
                                  e.target.style.display = 'none';
                                  if (e.target.nextElementSibling) e.target.nextElementSibling.style.display = 'flex';
                                }}
                              />
                            )}
                            <div 
                              className="w-full h-full bg-gradient-to-b from-neutral-900 to-black flex flex-col items-center justify-center p-1 text-center"
                              style={{ display: imgSrc ? 'none' : 'flex' }}
                            >
                              <PreviewIcon className="w-5 h-5 text-amber-400 mb-0.5" />
                              <span className="text-[10px] font-bold text-gray-100 truncate w-full px-1">{item.name}</span>
                            </div>
                          </div>
                          <div className="flex-1">
                            <h3 className="font-semibold text-gray-900 mb-1">{item.name}</h3>
                            <div className="flex items-center space-x-2 mb-2">
                              {item.category && String(item.category).trim() && (
                                <Badge variant="secondary" className="bg-orange-100 text-orange-700">
                                  {CATEGORIES.find(c => c.value === item.category)?.label || item.category}
                                </Badge>
                              )}
                              {item.price > 0 && (
                                <span className="text-xs font-semibold text-emerald-600">
                                  {item.currency || '₹'} {item.price}
                                </span>
                              )}
                            </div>
                            {Array.isArray(item.tags) && item.tags.filter(t => t && String(t).trim()).length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {item.tags.filter(t => t && String(t).trim()).slice(0, 3).map((tag) => (
                                  <span key={tag} className="text-xs px-2 py-1 bg-gray-100 text-gray-600 rounded">
                                    {tag}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center space-x-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handlePreview(item)}
                            className="border-green-200 text-green-700 hover:bg-green-50"
                          >
                            <Eye className="w-4 h-4 mr-2" />
                            Preview
                          </Button>
                          {isShowingAdded && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={(e) => handleDeleteCustomItem(e, item)}
                              className="text-red-500 hover:bg-red-50 p-2 h-8 w-8"
                              title="Delete custom item"
                            >
                              <Trash2 className="w-4 h-4" />
                            </Button>
                          )}
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                );
              }

              return (
                <Card key={item.id} className="bg-white/80 backdrop-blur-sm border-orange-100 hover:shadow-lg transition-all duration-200 group">
                  <CardContent className="p-0">
                    {/* Preview Image/Icon - Only shows item name on fallback, sleek black background */}
                    <div className="aspect-square bg-gradient-to-b from-neutral-900 via-neutral-950 to-black relative overflow-hidden rounded-t-lg flex items-center justify-center">
                      {imgSrc && (
                        <img
                          src={imgSrc}
                          alt={item.name}
                          className="w-full h-full object-contain p-2 transition-all duration-300 group-hover:scale-105 z-0"
                          onError={(e) => {
                            e.target.style.display = 'none';
                            if (e.target.nextElementSibling) e.target.nextElementSibling.style.display = 'flex';
                          }}
                        />
                      )}
                      
                      {/* Name-only fallback card when image is absent or errors */}
                      <div 
                        className="absolute inset-0 bg-gradient-to-b from-neutral-900 via-neutral-950 to-black flex flex-col items-center justify-center p-6 text-center text-white select-none z-0"
                        style={{ display: imgSrc ? 'none' : 'flex' }}
                      >
                        <div className="w-14 h-14 rounded-2xl bg-white/10 backdrop-blur-md flex items-center justify-center mb-3 shadow-inner border border-white/10">
                          {item.preview_type === '3d_model' ? (
                            <Box className="w-7 h-7 text-amber-400" />
                          ) : item.preview_type === '360_video' ? (
                            <Video className="w-7 h-7 text-amber-400" />
                          ) : (
                            <UtensilsCrossed className="w-7 h-7 text-amber-400" />
                          )}
                        </div>
                        <h4 className="font-bold text-lg line-clamp-2 px-2 drop-shadow-md text-white">{item.name}</h4>
                        <span className="text-xs uppercase tracking-wider font-semibold text-amber-400/90 mt-1">
                          {item.preview_type === '3d_model' ? '3D Model' : item.preview_type === '360_video' ? '360° Video' : 'Dish Preview'}
                        </span>
                      </div>

                      <div className="absolute inset-0 bg-black bg-opacity-0 group-hover:bg-opacity-25 transition-all duration-200 flex items-center justify-center opacity-0 group-hover:opacity-100 z-10">
                        <Button
                          size="sm"
                          onClick={() => handlePreview(item)}
                          className="bg-white text-gray-900 hover:bg-gray-100 shadow-md font-semibold"
                        >
                          <Eye className="w-4 h-4 mr-2" />
                          Preview
                        </Button>
                      </div>

                      {/* Delete icon for custom added items */}
                      {isShowingAdded && (
                        <button
                          type="button"
                          onClick={(e) => handleDeleteCustomItem(e, item)}
                          className="absolute top-2 right-2 w-7 h-7 rounded-full bg-black/60 hover:bg-red-600 text-white flex items-center justify-center shadow transition-colors z-20 border border-white/20"
                          title="Delete item"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>

                    {/* Content */}
                    <div className="p-4">
                      <div className="flex items-center justify-between mb-1">
                        <h3 className="font-semibold text-gray-900 truncate flex-1 mr-2" title={item.name}>
                          {item.name}
                        </h3>
                        {item.price > 0 && (
                          <span className="text-xs font-bold text-emerald-600 whitespace-nowrap">
                            {item.currency || '₹'} {item.price}
                          </span>
                        )}
                      </div>
                      {item.category && String(item.category).trim() && (
                        <div className="flex items-center space-x-2 mb-3">
                          <Badge variant="secondary" className="bg-orange-100 text-orange-700 text-xs">
                            {CATEGORIES.find(c => c.value === item.category)?.label || item.category}
                          </Badge>
                        </div>
                      )}
                      {Array.isArray(item.tags) && item.tags.filter(t => t && String(t).trim()).length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {item.tags.filter(t => t && String(t).trim()).slice(0, 2).map((tag) => (
                            <span key={tag} className="text-xs px-2 py-1 bg-gray-100 text-gray-600 rounded">
                              {tag}
                            </span>
                          ))}
                          {item.tags.filter(t => t && String(t).trim()).length > 2 && (
                            <span className="text-xs px-2 py-1 bg-gray-100 text-gray-600 rounded">
                              +{item.tags.filter(t => t && String(t).trim()).length - 2}
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}

        {/* Pagination controls */}
        {filteredItems.length > 0 && (
          <div className="flex items-center justify-between mt-6">
            <div className="text-sm text-gray-600">
              Showing {Math.min(start + 1, filteredItems.length)}–{Math.min(end, filteredItems.length)} of {filteredItems.length}
            </div>
            <div className="flex items-center space-x-2">
              <Button variant="outline" size="sm" disabled={page === 1} onClick={() => handleChangePage(Math.max(1, page - 1))}>Previous</Button>
              <span className="text-sm text-gray-700">Page {page} of {totalPages}</span>
              <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => handleChangePage(Math.min(totalPages, page + 1))}>Next</Button>
            </div>
          </div>
        )}
      </div>

      {/* Preview Modal */}
      <Dialog open={isPreviewOpen} onOpenChange={(open) => { if (!open) { setIsPreviewOpen(false); setPreviewItem(null); } }}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle className="flex items-center justify-between pr-4">
              <span className="truncate">{previewItem?.name}</span>
              {previewItem && (
                <Badge variant="outline" className="ml-2 text-xs">
                  {previewItem.preview_type === '3d_model' ? '🧊 3D Model' : previewItem.preview_type === '360_video' ? '🎬 360° Video' : '🖼️ Image'}
                </Badge>
              )}
            </DialogTitle>
          </DialogHeader>

          <div className="w-full pt-1">
            {previewItem && (
              <>
                {/* For Custom Added items: show ONLY the media that was built/uploaded */}
                {(isShowingAdded || previewItem.is_custom) ? (
                  <div className="w-full">
                    {/* 3D Model Only */}
                    {(previewItem.preview_type === '3d_model' || previewItem.preview_url?.toLowerCase().endsWith('.glb') || previewItem.preview_url?.toLowerCase().endsWith('.gltf') || previewItem.model_glb_url) ? (
                      <div className="w-full rounded-xl overflow-hidden bg-gradient-to-b from-gray-900 to-black relative flex items-center justify-center" style={{ minHeight: '420px', height: '420px' }}>
                        <model-viewer
                          src={resolveMediaUrl(previewItem.preview_url || previewItem.model_glb_url || previewItem.model_url)}
                          loading="lazy"
                          reveal="auto"
                          camera-controls
                          auto-rotate
                          auto-rotate-delay="1200"
                          rotation-per-second="18deg"
                          environment-image="neutral"
                          tone-mapping="aces"
                          exposure="1.05"
                          shadow-intensity="0.9"
                          shadow-softness="1"
                          interpolation-decay="120"
                          camera-orbit="0deg 72deg auto"
                          field-of-view="30deg"
                          interaction-prompt="none"
                          touch-action="pan-y"
                          style={{ width: '100%', height: '100%' }}
                        ></model-viewer>
                      </div>
                    ) : (previewItem.preview_type === '360_video' || previewItem.preview_url?.toLowerCase().endsWith('.mp4') || previewItem.preview_url?.toLowerCase().endsWith('.webm') || previewItem.video_url) ? (
                      /* Video Only */
                      <div className="w-full rounded-xl overflow-hidden bg-black flex items-center justify-center" style={{ maxHeight: '420px' }}>
                        <video
                          src={resolveMediaUrl(previewItem.preview_url || previewItem.video_url)}
                          controls
                          autoPlay
                          playsInline
                          className="max-h-[420px] max-w-full object-contain"
                        />
                      </div>
                    ) : (
                      /* Image Only - NEVER shows default image on error, only shows name */
                      <div className="w-full rounded-xl overflow-hidden bg-black/5 dark:bg-muted/40 flex items-center justify-center p-3" style={{ minHeight: '320px' }}>
                        <img
                          src={resolveMediaUrl(previewItem.preview_url || previewItem.image_url || previewItem.thumbnail_url)}
                          alt={previewItem.name}
                          className="max-h-[420px] max-w-full object-contain rounded-lg"
                          onError={(e) => {
                            e.target.style.display = 'none';
                            if (e.target.nextElementSibling) e.target.nextElementSibling.style.display = 'flex';
                          }}
                        />
                        <div className="flex-col items-center justify-center p-8 text-center" style={{ display: 'none' }}>
                          <Camera className="w-12 h-12 text-gray-400 mb-2" />
                          <h4 className="font-bold text-base text-gray-800 dark:text-gray-200">{previewItem.name}</h4>
                          <span className="text-xs text-gray-500 mt-1">{CATEGORIES.find(c => c.value === previewItem.category)?.label || previewItem.category}</span>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  /* Standard Library Items with 3 Tabs */
                  <Tabs defaultValue={previewItem.preview_type === '360_video' ? 'video' : (previewItem.preview_type === '3d_model' || previewItem.preview_url?.toLowerCase().endsWith('.glb') ? 'model' : 'image')} className="w-full">
                    <TabsList className="mb-3">
                      <TabsTrigger value="image">Image</TabsTrigger>
                      <TabsTrigger value="model">3D Model</TabsTrigger>
                      <TabsTrigger value="video">360° Video</TabsTrigger>
                    </TabsList>

                    <TabsContent value="image">
                      <div className="w-full aspect-video flex items-center justify-center bg-black/5 rounded-lg overflow-hidden relative">
                        <img
                          src={resolveMediaUrl(previewItem.image_url || previewItem.thumbnail_url || previewItem.preview_url)}
                          alt={previewItem.name}
                          className="w-full h-full object-contain bg-black"
                          loading="eager"
                          onError={(e) => {
                            e.target.style.display = 'none';
                            if (e.target.nextElementSibling) e.target.nextElementSibling.style.display = 'flex';
                          }}
                        />
                        <div className="flex-col items-center justify-center p-6 text-center text-white" style={{ display: 'none' }}>
                          <h4 className="font-bold text-base">{previewItem.name}</h4>
                        </div>
                      </div>
                    </TabsContent>

                    <TabsContent value="model">
                      <div className="w-full aspect-video flex items-center justify-center bg-black/5 rounded-lg overflow-hidden relative">
                        {previewItem.model_url && !previewItem.model_url.endsWith('.glb') ? (
                          <iframe
                            src={previewItem.model_url}
                            title={`3D model of ${previewItem.name}`}
                            className="w-full h-full border-0"
                            allow="autoplay; fullscreen; vr"
                            allowFullScreen
                            style={{ minHeight: '400px' }}
                          />
                        ) : (previewItem.model_glb_url || previewItem.preview_url || previewItem.model_url) ? (
                          <model-viewer
                            src={resolveMediaUrl(previewItem.model_glb_url || previewItem.preview_url || previewItem.model_url)}
                            loading="lazy"
                            reveal="auto"
                            camera-controls
                            auto-rotate
                            auto-rotate-delay="1200"
                            rotation-per-second="18deg"
                            environment-image="neutral"
                            tone-mapping="aces"
                            exposure="1.05"
                            shadow-intensity="0.9"
                            shadow-softness="1"
                            interpolation-decay="120"
                            camera-orbit="0deg 72deg auto"
                            field-of-view="30deg"
                            interaction-prompt="none"
                            touch-action="pan-y"
                            style={{ width: '100%', height: '100%', minHeight: '400px' }}
                          />
                        ) : (
                          <div className="w-full h-full flex items-center justify-center text-gray-600">
                            <div className="text-center p-4">
                              <p className="text-red-500 font-medium">No 3D model available</p>
                              <p className="text-gray-600 text-sm mt-2">This item does not have a 3D model URL</p>
                            </div>
                          </div>
                        )}
                      </div>
                    </TabsContent>

                    <TabsContent value="video">
                      <div className="w-full aspect-video flex items-center justify-center bg-black/5 rounded-lg overflow-hidden relative">
                        {(previewItem.video_url || previewItem.preview_url) ? (
                          <video
                            src={resolveMediaUrl(previewItem.video_url || previewItem.preview_url)}
                            controls
                            autoPlay
                            playsInline
                            className="w-full h-full object-contain bg-black"
                            poster={resolveMediaUrl(previewItem.image_url)}
                            onError={(e) => {
                              console.error("Failed to load video:", previewItem.video_url, e);
                            }}
                          />
                        ) : (
                          <div className="w-full h-full flex items-center justify-center text-gray-600">
                            <div className="text-center p-4">
                              <p className="text-red-500 font-medium">No 360° video available</p>
                              <p className="text-gray-600 text-sm mt-2">This item does not have a 360° video URL</p>
                            </div>
                          </div>
                        )}
                      </div>
                    </TabsContent>
                  </Tabs>
                )}
              </>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}