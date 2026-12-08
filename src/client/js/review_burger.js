import { createApp, ref, watch, onMounted, computed } from 'vue';

const app = createApp({
    delimiters: ['[[', ']]'],
    setup() {
        const formData = ref({
            location_id: null,
            date: null,
            burger_name: '',
            bun_rating: null,
            bun_remarks: '',
            patty_rating: null,
            patty_remarks: '',
            toppings_rating: null,
            toppings_remarks: '',
            fries_rating: null,
            fries_remarks: '',
            taste_total_rating: null,
            taste_total_remarks: '',
            location_rating: null,
            location_remarks: '',
            value_rating: null,
            value_remarks: '',
            x_factor_rating: null,
            x_factor_remarks: '',
            overall_remarks: '',
        });
        var locations = ref([1, 2, 3]);

        onMounted(() => {
            fetchLocations();
        });

        const fetchBurgerReview = async (location_id) => {
            try {
                const response = await fetch(`/rest/burger_review/${location_id}`);
                const data = await response.json();
                if (data) {
                    formData.value['date'] = data['date'];
                    formData.value['burger_name'] = data['burger_name'];
                    formData.value['bun_rating'] = data['bun_rating'];
                    formData.value['bun_remarks'] = data['bun_remarks'];
                    formData.value['patty_rating'] = data['patty_rating'];
                    formData.value['patty_remarks'] = data['patty_remarks'];
                    formData.value['toppings_rating'] = data['toppings_rating'];
                    formData.value['toppings_remarks'] = data['toppings_remarks'];
                    formData.value['fries_rating'] = data['fries_rating'];
                    formData.value['fries_remarks'] = data['fries_remarks'];
                    formData.value['taste_total_rating'] = data['taste_total_rating'];
                    formData.value['taste_total_remarks'] = data['taste_total_remarks'];
                    formData.value['location_rating'] = data['location_rating'];
                    formData.value['location_remarks'] = data['location_remarks'];
                    formData.value['value_rating'] = data['value_rating'];
                    formData.value['value_remarks'] = data['value_remarks'];
                    formData.value['x_factor_rating'] = data['x_factor_rating'];
                    formData.value['x_factor_remarks'] = data['x_factor_remarks'];
                    formData.value['overall_remarks'] = data['overall_remarks'];
                    }
                console.log('Fetched burger review:', formData);
            } catch (error) {
                console.error(error);
            }
        };

        // Same formula as the server: the average of all ratings, where fries only
        // count when rated. <select> values are strings, and '' means not rated.
        const REQUIRED_RATINGS = ['bun_rating', 'patty_rating', 'toppings_rating', 'taste_total_rating',
                                  'location_rating', 'value_rating', 'x_factor_rating'];
        const toRating = (value) => (value === null || value === undefined || value === '') ? null : Number(value);
        const overallRating = computed(() => {
            const ratings = [...REQUIRED_RATINGS, 'fries_rating']
                .map((field) => toRating(formData.value[field]))
                .filter((rating) => rating !== null);
            if (ratings.length === 0) {
                return '-';
            }
            const average = ratings.reduce((sum, rating) => sum + rating, 0) / ratings.length;
            return Math.round(average * 100) / 100;
        });

        const fetchLocations = async () => {
            try {
                const response = await fetch('/rest/burger_locations');
                const data = await response.json();
                if (data) {
                    locations.value = data;
                }
            } catch (error) {
                console.error(error);
            }
        };

        watch(
        () => formData.value.location_id, (newVal) => {
            if (newVal) {
                fetchBurgerReview(newVal);
                console.log('Fetching burger review for location_id:', newVal);
            }
        });
        return {
            formData,
            overallRating,
            locations,
            fetchBurgerReview
        };
    }
});

app.mount('#app');